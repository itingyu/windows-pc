"""windows_pc_mcp.server — one FastMCP app over the unified Runtime.

Desktop tools come from :mod:`windows_pc_mcp.desktop_core` (vendored Windows-MCP
source), browser tools from :mod:`windows_pc_mcp.browser` (Python port of the
Playwright MCP backend). Both are registered on the same FastMCP instance and
share one lifespan, one security middleware chain and one settings object.
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastmcp import FastMCP

from .browser.context import BrowserContext
from .browser.tools import register_browser_tools
from .config import Settings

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

    from .desktop_core.tools import register_all

    register_all(
        mcp,
        get_desktop=lambda: runtime.desktop,
        get_analytics=lambda: runtime.analytics,
    )
    register_browser_tools(mcp, get_context=lambda: runtime.browser)
    return mcp
