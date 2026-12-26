"""windows_pc_mcp.server — one FastMCP app over the unified Runtime.

All tools live in one module, :mod:`windows_pc_mcp.desktop_core`: the desktop
tools (vendored Windows-MCP source) plus its ``browser`` subpackage (Python port
of the Playwright MCP backend). Both groups are registered through the single
``desktop_core.tools.register_all`` entry point on the same FastMCP instance and
share one lifespan, one security middleware chain and one settings object.
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastmcp import FastMCP

from .config import Settings
from .desktop_core.browser.context import BrowserContext

INSTRUCTIONS = (
    "Windows PC MCP server. It exposes two tool groups on one endpoint: "
    "desktop tools for the Windows desktop/native apps (Snapshot, Screenshot, Click, Type, "
    "App, PowerShell, Registry, ...) and browser_* tools for a Chrome browser attached over "
    "CDP (navigate, snapshot, click, type, take_screenshot, ...). "
    "Use desktop tools for native windows and browser_* tools for web pages."
)


@dataclass
class Runtime:
    settings: Settings
    desktop: Any = None
    watchdog: Any = None
    analytics: Any = None
    browser: BrowserContext | None = None


def _watchdog_enabled() -> bool:
    return (os.environ.get("WINDOWS_MCP_WATCHDOG") or "").strip().lower() not in {
        "off", "0", "false", "no", "disabled",
    }


def create_app(settings: Settings) -> FastMCP:
    runtime = Runtime(settings=settings)

    @asynccontextmanager
    async def lifespan(app: FastMCP):
        from .desktop_core.desktop.service import Desktop
        from .desktop_core.infrastructure import PostHogAnalytics

        # Telemetry is OFF by default (desktop_core upstream defaults to on); set
        # ANONYMIZED_TELEMETRY=true/1/yes to opt in.
        if os.getenv("ANONYMIZED_TELEMETRY", "false").strip().lower() in {"1", "true", "yes", "on"}:
            try:
                runtime.analytics = PostHogAnalytics()
            except Exception:
                runtime.analytics = None
        runtime.desktop = Desktop()
        if _watchdog_enabled():
            from .desktop_core.watchdog.service import WatchDog

            runtime.watchdog = WatchDog()
            runtime.watchdog.set_focus_callback(runtime.desktop.tree.on_focus_change)
        runtime.browser = BrowserContext(
            cdp_url=settings.cdp_url,
            chrome_path=settings.chrome_path,
            chrome_profile=settings.chrome_profile,
            auto_launch=settings.auto_launch,
        )
        try:
            if runtime.watchdog is not None:
                runtime.watchdog.start()
            yield runtime
        finally:
            if runtime.watchdog is not None:
                try:
                    runtime.watchdog.stop()
                except Exception:
                    pass
            if runtime.analytics is not None:
                try:
                    await runtime.analytics.close()
                except Exception:
                    pass
            if runtime.browser is not None:
                await runtime.browser.shutdown()

    mcp = FastMCP(name="windows-pc", instructions=INSTRUCTIONS, lifespan=lifespan)
    tools_mode = (settings.tools or "all").strip().lower()
    exclude = {t.strip() for t in settings.exclude_tools if t and t.strip()}
    scope = _ToolScope(mcp, exclude=exclude, brief=settings.brief_tools)

    from .desktop_core.tools import register_all

    register_all(
        scope,
        get_desktop=(lambda: runtime.desktop) if tools_mode in ("all", "desktop") else None,
        get_analytics=lambda: runtime.analytics,
        get_browser=(lambda: runtime.browser) if tools_mode in ("all", "browser") else None,
    )
    return mcp


def brief_description(text: str, limit: int = 120) -> str:
    """First sentence of a tool description (token-lean schema mode)."""
    t = " ".join(str(text or "").split())
    for mark in (". ", "! ", "? "):
        i = t.find(mark)
        if i != -1 and i + 1 <= limit:
            t = t[: i + 1]
            break
    if len(t) > limit:
        t = t[: limit - 3].rstrip() + "..."
    return t


class _ToolScope:
    """Thin proxy around FastMCP: drops excluded tools, optionally briefens descriptions."""

    def __init__(self, mcp, *, exclude: set[str], brief: bool):
        self._mcp = mcp
        self._exclude = exclude
        self._brief = brief

    def tool(self, *args, **kwargs):
        name = kwargs.get("name")
        if not name and args and callable(args[0]):
            name = getattr(args[0], "__name__", "")
        if name in self._exclude:
            return lambda fn: fn
        if self._brief and kwargs.get("description"):
            kwargs["description"] = brief_description(kwargs["description"])
        return self._mcp.tool(*args, **kwargs)

    def __getattr__(self, item):
        return getattr(self._mcp, item)
