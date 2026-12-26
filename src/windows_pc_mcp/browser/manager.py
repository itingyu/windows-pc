"""Async browser manager: attach to Chrome over CDP (Playwright for Python)."""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time
from urllib.parse import urlparse

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    async_playwright,
)

DEFAULT_CDP_URL = "http://127.0.0.1:9222"
DEFAULT_PROFILE = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
    "windows-pc-mcp",
    "chrome-profile",
)

_SNAPSHOT_JS = r"""
() => {
  document.querySelectorAll('[data-winpc-ref]').forEach(e => e.removeAttribute('data-winpc-ref'));
  const out = [];
  let n = 0;
  const sel = 'a[href],button,input,textarea,select,option,summary,[role],[contenteditable="true"],[tabindex]:not([tabindex="-1"])';
  for (const el of document.querySelectorAll(sel)) {
    if (out.length >= 250) break;
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    if (!r.width || !r.height || cs.visibility === 'hidden' || cs.display === 'none') continue;
    n++;
    const ref = 'e' + n;
    el.setAttribute('data-winpc-ref', ref);
    let role = el.getAttribute('role') || '';
    if (!role) {
      const tag = el.tagName.toLowerCase();
      if (tag === 'a') role = 'link';
      else if (tag === 'button' || tag === 'summary') role = 'button';
      else if (tag === 'textarea') role = 'textbox';
      else if (tag === 'select') role = 'combobox';
      else if (tag === 'option') role = 'option';
      else if (tag === 'input') {
        const t = (el.type || 'text').toLowerCase();
        role = ({checkbox:'checkbox', radio:'radio', button:'button', submit:'button',
                 reset:'button', range:'slider', file:'button', number:'spinbutton'})[t] || 'textbox';
      } else role = 'generic';
    }
    const t = (el.type || '').toLowerCase();
    let label = el.getAttribute('aria-label') || el.getAttribute('placeholder') ||
                el.getAttribute('alt') || el.getAttribute('title') ||
                ((el.innerText || '').trim()) || (t === 'password' ? '' : (el.value || '')) ||
                el.getAttribute('name') || '';
    label = String(label).replace(/\s+/g, ' ').trim().slice(0, 120);
    out.push({ref, role, label, tag: el.tagName.toLowerCase()});
  }
  const bodyText = document.body ? (document.body.innerText || '').replace(/\s+/g, ' ').trim() : '';
  return {title: document.title, url: location.href, elements: out, text: bodyText.slice(0, 6000)};
}
"""


def _find_chrome() -> str | None:
    env = os.environ.get("WINPC_CHROME_PATH", "")
    cands = [
        env,
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), r"Google\Chrome\Application\chrome.exe"),
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), r"Google\Chrome\Application\chrome.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Google\Chrome\Application\chrome.exe"),
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


class BrowserManager:
    """Lazily connects to a running Chrome (CDP), or launches Chrome itself."""

    def __init__(self, cdp_url: str = DEFAULT_CDP_URL, chrome_path: str | None = None,
                 chrome_profile: str | None = None, auto_launch: bool = True):
        self.cdp_url = cdp_url.rstrip("/")
        self.chrome_path = chrome_path or None
        self.chrome_profile = chrome_profile or DEFAULT_PROFILE
        self.auto_launch = auto_launch
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._active: Page | None = None
        self._console: dict[int, list[str]] = {}
        self._last_dialog: str | None = None

    # ----- connection -----------------------------------------------------
    async def ensure(self) -> Browser:
        if self._browser is not None and self._browser.is_connected():
            return self._browser
        try:
            return await self._connect()
        except Exception as first:
            if not self.auto_launch:
                raise RuntimeError(f"cannot attach to Chrome CDP {self.cdp_url}: {first}") from first
            await self._launch_chrome()
            return await self._connect()

    async def _connect(self) -> Browser:
        if self._pw is None:
            self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.connect_over_cdp(self.cdp_url)
        return self._browser

    async def _launch_chrome(self) -> None:
        exe = self.chrome_path or _find_chrome()
        if not exe:
            raise RuntimeError("Chrome not found (set WINPC_CHROME_PATH or --chrome-path)")
        port = urlparse(self.cdp_url).port or 9222
        os.makedirs(self.chrome_profile, exist_ok=True)
        flags = 0
        if os.name == "nt":
            flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
        subprocess.Popen(
            [exe, f"--remote-debugging-port={port}", f"--user-data-dir={self.chrome_profile}",
             "--no-first-run", "--no-default-browser-check"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
        )
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                _r, w = await asyncio.open_connection("127.0.0.1", port)
                w.close()
                await w.wait_closed()
                return
            except OSError:
                await asyncio.sleep(0.5)
        raise RuntimeError(f"Chrome CDP port {port} did not come up within 20s")

    # ----- context / page -------------------------------------------------
    async def context(self) -> BrowserContext:
        b = await self.ensure()
        return b.contexts[0] if b.contexts else await b.new_context()

    def _track(self, page: Page) -> None:
        key = id(page)
        if key in self._console:
            return
        self._console[key] = []

        def on_console(msg):
            try:
                self._console.setdefault(key, []).append(f"[{msg.type}] {msg.text}"[:500])
                del self._console[key][:-200]
            except Exception:
                pass

        def on_dialog(dialog):
            try:
                self._last_dialog = f"{dialog.type}: {dialog.message}"[:500]
                asyncio.ensure_future(dialog.dismiss())
            except Exception:
                pass

        page.on("console", on_console)
        page.on("dialog", on_dialog)

    async def page(self) -> Page:
        ctx = await self.context()
        for p in ctx.pages:
            self._track(p)
        if self._active is not None and not self._active.is_closed() and self._active in ctx.pages:
            return self._active
        if ctx.pages:
            self._active = ctx.pages[-1]
        else:
            self._active = await ctx.new_page()
        self._track(self._active)
        return self._active

    async def new_tab(self) -> Page:
        ctx = await self.context()
        p = await ctx.new_page()
        self._track(p)
        self._active = p
        return p

    def set_active(self, page: Page) -> None:
        self._track(page)
        self._active = page
    # ----- operations -----------------------------------------------------
    async def _summary(self, page: Page) -> str:
        try:
            title = await page.title()
        except Exception:
            title = ""
        return f"Page URL: {page.url}\nPage Title: {title}"

    async def navigate(self, url: str, new_tab: bool = False) -> str:
        page = await self.new_tab() if new_tab else await self.page()
        resp = await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        try:
            await page.wait_for_load_state("load", timeout=5000)
        except Exception:
            pass
        status = f"HTTP {resp.status}" if resp is not None else ""
        return f"Navigated.\n{await self._summary(page)} {status}\nCall browser_snapshot for element refs."

    async def snapshot(self, include_text: bool = False) -> str:
        page = await self.page()
        info = await page.evaluate(_SNAPSHOT_JS)
        lines = [f"Page URL: {info.get('url')}", f"Page Title: {info.get('title')}",
                 f"### Elements ({len(info.get('elements', []))})"]
        for e in info.get("elements", []):
            lines.append(f"- [{e['ref']}] {e['role']} \"{e['label']}\"")
        if not info.get("elements"):
            lines.append("(no interactive elements found — try include_text=true or browser_evaluate)")
        if include_text:
            lines += ["### Text", info.get("text") or "(empty)"]
        if self._last_dialog:
            lines.append(f"### Last dialog (auto-dismissed): {self._last_dialog}")
            self._last_dialog = None
        return "\n".join(lines)

    async def _locator(self, page: Page, ref=None, selector=None):
        if ref:
            loc = page.locator(f'[data-winpc-ref="{ref}"]').first
            if await loc.count() == 0:
                raise ValueError(f"ref {ref!r} not found; the page changed — call browser_snapshot again")
            return loc
        if selector:
            return page.locator(selector).first
        raise ValueError("pass ref (from browser_snapshot) or selector")

    async def click(self, ref: str = "", selector: str = "") -> str:
        page = await self.page()
        loc = await self._locator(page, ref, selector)
        await loc.click(timeout=10000)
        return f"Clicked {ref or selector}.\n{await self._summary(page)}"

    async def type_text(self, ref: str, text: str, submit: bool = False) -> str:
        page = await self.page()
        loc = await self._locator(page, ref)
        await loc.fill(text, timeout=10000)
        if submit:
            await loc.press("Enter")
            try:
                await page.wait_for_load_state("domcontentloaded", timeout=5000)
            except Exception:
                pass
        return f"Typed into {ref}" + (" and pressed Enter." if submit else ".")

    async def fill_form(self, fields: list[dict]) -> str:
        page = await self.page()
        done = []
        for f in fields:
            ref, value = f.get("ref", ""), str(f.get("value", ""))
            loc = await self._locator(page, ref)
            tag = await loc.evaluate("el => el.tagName.toLowerCase()")
            if tag == "select":
                await loc.select_option(value=[value])
            else:
                await loc.fill(value, timeout=10000)
            done.append(ref)
        return "Filled: " + ", ".join(done)

    async def select_option(self, ref: str, values: list[str]) -> str:
        page = await self.page()
        loc = await self._locator(page, ref)
        await loc.select_option(value=values)
        return f"Selected {values} on {ref}"

    async def hover(self, ref: str) -> str:
        page = await self.page()
        loc = await self._locator(page, ref)
        await loc.hover(timeout=10000)
        return f"Hovered {ref}"

    async def press_key(self, key: str) -> str:
        page = await self.page()
        await page.keyboard.press(key)
        return f"Pressed {key}"

    async def evaluate(self, function: str) -> str:
        page = await self.page()
        result = await page.evaluate(function)
        try:
            return json.dumps(result, ensure_ascii=False, default=str)[:8000]
        except Exception:
            return str(result)[:8000]

    async def screenshot_bytes(self, full_page: bool = False, ref: str = "") -> bytes:
        page = await self.page()
        if ref:
            return await (await self._locator(page, ref)).screenshot(type="png")
        return await page.screenshot(type="png", full_page=full_page)

    async def wait_for(self, time_seconds: float = 0, text: str = "", text_gone: str = "") -> str:
        page = await self.page()
        if time_seconds > 0:
            await asyncio.sleep(min(time_seconds, 30))
        if text:
            await page.get_by_text(text).first.wait_for(state="visible", timeout=15000)
        if text_gone:
            await page.get_by_text(text_gone).first.wait_for(state="hidden", timeout=15000)
        return f"Waited (time={time_seconds}, text={text!r}, text_gone={text_gone!r})"

    async def back(self) -> str:
        page = await self.page()
        await page.go_back(timeout=15000)
        return f"Went back.\n{await self._summary(page)}"

    async def tabs(self, action: str = "list", index: int = -1, url: str = "") -> str:
        ctx = await self.context()
        pages = ctx.pages
        if action == "list":
            out = []
            for i, p in enumerate(pages):
                mark = " *" if p is self._active else ""
                try:
                    t = await p.title()
                except Exception:
                    t = ""
                out.append(f"[{i}]{mark} {t} — {p.url}")
            return "\n".join(out) or "(no tabs)"
        if action == "new":
            p = await self.new_tab()
            if url:
                await p.goto(url, wait_until="domcontentloaded", timeout=30000)
            return f"Opened tab {len(ctx.pages) - 1}: {await self._summary(p)}"
        if action == "select":
            if index < 0 or index >= len(pages):
                raise ValueError(f"tab index {index} out of range (0..{len(pages) - 1})")
            self.set_active(pages[index])
            return f"Selected tab {index}: {await self._summary(pages[index])}"
        if action == "close":
            idx = index if index >= 0 else (pages.index(self._active) if self._active in pages else len(pages) - 1)
            if idx < 0 or idx >= len(pages):
                raise ValueError("bad tab index")
            await pages[idx].close()
            left = ctx.pages
            if left:
                self._active = left[-1]
            return f"Closed tab {idx}; {len(left)} tabs left."
        raise ValueError("action must be list|new|select|close")

    async def console_messages(self, limit: int = 20) -> str:
        page = await self.page()
        lines = self._console.get(id(page), [])
        return "\n".join(lines[-limit:]) or "(no console messages)"
