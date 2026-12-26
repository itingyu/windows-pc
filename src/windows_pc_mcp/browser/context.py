"""browser.context — Chrome CDP connection + Tab list (Python port of Playwright MCP's Context)."""
from __future__ import annotations

import asyncio
import os
import subprocess
import time
from urllib.parse import urlparse

from playwright.async_api import Browser, BrowserContext as PwContext, Page, Playwright, async_playwright

from .errors import BrowserError
from .tab import Tab


def find_chrome() -> str | None:
    env = os.environ.get("WINPC_CHROME_PATH") or os.environ.get("CHROME_PATH")
    if env and os.path.isfile(env):
        return env
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    local = os.environ.get("LOCALAPPDATA", "")
    cands = [
        os.path.join(pf, r"Google\Chrome\Application\chrome.exe"),
        os.path.join(pf86, r"Google\Chrome\Application\chrome.exe"),
        os.path.join(local, r"Google\Chrome\Application\chrome.exe"),
        r"H:\Program Files\Google\Chrome\Application\chrome.exe",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


class BrowserContext:
    """Owns the Playwright connection to Chrome (via CDP) and the Tab wrappers."""

    def __init__(self, cdp_url: str = "http://127.0.0.1:47822", chrome_path: str | None = None,
                 chrome_profile: str | None = None, auto_launch: bool = True) -> None:
        self.cdp_url = cdp_url.rstrip("/")
        self.chrome_path = chrome_path
        self.chrome_profile = chrome_profile or os.path.join(
            os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "windows-pc-mcp", "chrome-profile")
        self.auto_launch = auto_launch
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._tabs: list[Tab] = []
        self._current: Tab | None = None
        self.lock = asyncio.Lock()   # serializes all browser tool calls (one shared Chrome)

    async def _connect(self) -> None:
        if self._pw is None:
            self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.connect_over_cdp(self.cdp_url)

    async def _launch_chrome(self) -> None:
        exe = self.chrome_path or find_chrome()
        if not exe:
            raise BrowserError("Chrome not found; set WINPC_CHROME_PATH or --chrome-path")
        os.makedirs(self.chrome_profile, exist_ok=True)
        port = urlparse(self.cdp_url).port or 47822
        flags = 0
        for attr in ("DETACHED_PROCESS", "CREATE_NEW_PROCESS_GROUP"):
            flags |= getattr(subprocess, attr, 0)
        subprocess.Popen(
            [exe, f"--remote-debugging-port={port}", f"--user-data-dir={self.chrome_profile}",
             "--no-first-run", "--no-default-browser-check"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        deadline = time.time() + 25
        while time.time() < deadline:
            try:
                _r, w = await asyncio.open_connection("127.0.0.1", port)
                w.close()
                await w.wait_closed()
                return
            except OSError:
                await asyncio.sleep(0.5)
        raise BrowserError(f"Chrome CDP port {port} did not open in 25s")

    async def ensure(self) -> None:
        if self._browser is not None and self._browser.is_connected():
            return
        try:
            await self._connect()
        except Exception as first:
            if not self.auto_launch:
                raise BrowserError(f"cannot connect to Chrome CDP at {self.cdp_url}: {first}")
            await self._launch_chrome()
            await self._connect()

    async def pw_context(self) -> PwContext:
        await self.ensure()
        assert self._browser is not None
        if self._browser.contexts:
            return self._browser.contexts[0]
        return await self._browser.new_context()

    def _tab_for(self, page: Page) -> Tab:
        for t in self._tabs:
            if t.page is page:
                return t
        t = Tab(page, self)
        self._tabs.append(t)
        return t

    async def sync_tabs(self) -> list[Tab]:
        ctx = await self.pw_context()
        pages = [p for p in ctx.pages if not p.is_closed()]
        self._tabs = [self._tab_for(p) for p in pages]
        if self._current is None or self._current not in self._tabs:
            self._current = self._tabs[-1] if self._tabs else None
        return self._tabs

    async def current_tab(self, create: bool = True) -> Tab:
        tabs = await self.sync_tabs()
        if not tabs and create:
            ctx = await self.pw_context()
            await ctx.new_page()
            tabs = await self.sync_tabs()
            self._current = tabs[-1] if tabs else None
        if self._current is None:
            raise BrowserError("no open tab — call browser_tabs(action='new') first")
        return self._current
    # ----- tabs -------------------------------------------------------------
    async def list_tabs_text(self) -> str:
        tabs = await self.sync_tabs()
        if not tabs:
            return "(no open tabs)"
        lines = []
        for i, t in enumerate(tabs):
            cur = "(current) " if t is self._current else ""
            title = await t.title()
            lines.append(f"- {i}: {cur}[{title}]({t.page.url})")
        return "\n".join(lines)

    async def tabs(self, action: str = "list", index: int = -1, url: str = "") -> str:
        action = (action or "list").lower()
        if action == "list":
            return await self.list_tabs_text()
        if action == "new":
            ctx = await self.pw_context()
            page = await ctx.new_page()
            tab = self._tab_for(page)
            self._current = tab
            if url:
                return await tab.navigate(url)
            return await tab.page_report("Opened a new tab")
        if action == "select":
            tabs = await self.sync_tabs()
            if not tabs:
                raise BrowserError("no open tabs")
            idx = index if index >= 0 else len(tabs) - 1
            if idx >= len(tabs):
                raise BrowserError(f"tab index {idx} out of range (0..{len(tabs) - 1})")
            self._current = tabs[idx]
            return await self._current.page_report(f"Selected tab {idx}")
        if action == "close":
            tabs = await self.sync_tabs()
            if not tabs:
                return "(no open tabs)"
            if index >= 0:
                idx = index
            elif self._current in tabs:
                idx = tabs.index(self._current)
            else:
                idx = len(tabs) - 1
            if idx >= len(tabs):
                raise BrowserError(f"tab index {idx} out of range (0..{len(tabs) - 1})")
            was_current = tabs[idx] is self._current
            await tabs[idx].page.close()
            if was_current:
                self._current = None          # sync_tabs picks a neighbour; non-current close keeps current
            left = await self.sync_tabs()
            return f"Closed tab {idx}. Open tabs: {len(left)}"
        raise BrowserError("action must be one of: list, new, select, close")

    # ----- window / lifecycle -------------------------------------------------
    async def resize(self, width: int, height: int) -> str:
        tab = await self.current_tab()
        w, h = max(200, int(width)), max(200, int(height))
        ctx = await self.pw_context()
        try:
            cdp = await ctx.new_cdp_session(tab.page)
            win = await cdp.send("Browser.getWindowForTarget")
            await cdp.send("Browser.setWindowBounds",
                           {"windowId": win["windowId"], "bounds": {"width": w, "height": h}})
            try:
                await cdp.detach()
            except Exception:
                pass
            return f"Resized the browser window to {w}x{h}"
        except Exception as exc:
            try:
                await tab.page.set_viewport_size({"width": w, "height": h})
                return f"Set viewport to {w}x{h} (window resize unavailable: {str(exc)[:120]})"
            except Exception as exc2:
                raise BrowserError(f"resize failed: {exc}; {exc2}")

    async def close_browser(self) -> str:
        if self._browser is None:
            return "No browser is attached."
        try:
            await self._browser.close()
        except Exception:
            pass
        self._browser = None
        self._tabs.clear()
        self._current = None
        return "Closed the browser."

    async def shutdown(self) -> None:
        if self._pw is not None:
            try:
                await self._pw.stop()
            except Exception:
                pass
            self._pw = None
