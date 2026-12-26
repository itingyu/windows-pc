"""Async browser manager: attach to Chrome over CDP (Playwright for Python)."""
from __future__ import annotations

import asyncio
import base64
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
        self._pending_dialog = None          # playwright Dialog held until browser_handle_dialog
        self._net: dict[int, list[dict]] = {}
        self._net_by_req: dict[int, dict] = {}
        self._chooser: dict[int, object] = {}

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
            # Hold the dialog: page() raises until browser_handle_dialog resolves it.
            self._pending_dialog = dialog

        page.on("console", on_console)
        page.on("dialog", on_dialog)
        self._net.setdefault(key, [])
        page.on("request", lambda r, k=key: self._on_net_request(k, r))
        page.on("response", lambda r, k=key: self._on_net_response(k, r))
        page.on("requestfailed", lambda r, k=key: self._on_net_failed(k, r))
        page.on("filechooser", lambda fc, k=key: self._chooser.__setitem__(k, fc))

    # ----- network / filechooser bookkeeping --------------------------------
    def _net_entry(self, key: int, request) -> dict:
        ent = self._net_by_req.get(id(request))
        if ent is None:
            ent = {"index": len(self._net.setdefault(key, [])), "method": request.method,
                   "url": request.url, "resource_type": request.resource_type,
                   "status": None, "ok": None, "failure": None}
            try:
                ent["request_headers"] = request.headers
                ent["post_data"] = (request.post_data or "")[:2000]
            except Exception:
                pass
            self._net[key].append(ent)
            self._net_by_req[id(request)] = ent
            if len(self._net[key]) > 200:
                self._net[key] = self._net[key][-200:]
        return ent

    def _on_net_request(self, key: int, request) -> None:
        try:
            self._net_entry(key, request)
        except Exception:
            pass

    def _on_net_response(self, key: int, response) -> None:
        try:
            ent = self._net_entry(key, response.request)
            ent["status"] = response.status
            ent["ok"] = response.ok
            ent["response_headers"] = response.headers
        except Exception:
            pass

    def _on_net_failed(self, key: int, request) -> None:
        try:
            self._net_entry(key, request)["failure"] = request.failure
        except Exception:
            pass

    async def page(self) -> Page:
        if self._pending_dialog is not None:
            d = self._pending_dialog
            raise RuntimeError(
                f"a JS dialog is open ({d.type}: {d.message[:200]}) — "
                "call browser_handle_dialog with accept true/false first"
            )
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
    # ----- extra tools (Playwright MCP parity) ------------------------------
    async def close_page(self) -> str:
        ctx = await self.context()
        page = await self.page()
        await page.close()
        self._active = None
        return f"Closed the tab; {len(ctx.pages)} tabs left."

    async def resize(self, width: int, height: int) -> str:
        page = await self.page()
        w, h = max(100, int(width)), max(100, int(height))
        try:
            ctx = await self.context()
            cdp = await ctx.new_cdp_session(page)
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
                await page.set_viewport_size({"width": w, "height": h})
                return f"Set viewport to {w}x{h} (window resize unavailable: {str(exc)[:120]})"
            except Exception as exc2:
                raise RuntimeError(f"resize failed: {exc}; {exc2}")

    async def handle_dialog(self, accept: bool = True, prompt_text: str = "") -> str:
        dialog = self._pending_dialog
        if dialog is None:
            return "No dialog is open."
        self._pending_dialog = None
        msg = f"{dialog.type}: {dialog.message}"[:300]
        if accept:
            if prompt_text:
                await dialog.accept(prompt_text)
            else:
                await dialog.accept()
        else:
            await dialog.dismiss()
        return f"{'Accepted' if accept else 'Dismissed'} dialog: {msg}"

    async def emulate_media(self, media: str = "", color_scheme: str = "", reduced_motion: str = "",
                            forced_colors: str = "", contrast: str = "") -> str:
        page = await self.page()
        kw: dict = {}
        if media:
            kw["media"] = media
        if color_scheme:
            kw["color_scheme"] = color_scheme
        if reduced_motion:
            kw["reduced_motion"] = reduced_motion
        if forced_colors:
            kw["forced_colors"] = forced_colors
        if contrast:
            kw["contrast"] = contrast
        if not kw:
            kw = {"media": "screen", "color_scheme": "no-preference"}
        try:
            await page.emulate_media(**kw)
        except TypeError:
            kw.pop("contrast", None)
            kw.pop("forced_colors", None)
            await page.emulate_media(**kw)
        return f"Emulated media: {kw}"

    async def file_upload(self, ref: str = "", paths: list[str] | None = None) -> str:
        paths = [p for p in (paths or []) if p]
        if not paths:
            raise ValueError("paths must list at least one local file")
        page = await self.page()
        if ref:
            loc = await self._locator(page, ref)
            await loc.set_input_files(paths, timeout=10000)
            return f"Uploaded {len(paths)} file(s) to {ref}"
        chooser = self._chooser.pop(id(page), None)
        if chooser is not None:
            await chooser.set_files(paths)
            return f"Uploaded {len(paths)} file(s) to the pending file chooser"
        raise ValueError("no pending file chooser and no ref given — click the file input first, or pass ref")

    async def drag(self, from_ref: str, to_ref: str) -> str:
        page = await self.page()
        src = await self._locator(page, from_ref)
        dst = await self._locator(page, to_ref)
        await src.drag_to(dst, timeout=15000)
        return f"Dragged {from_ref} to {to_ref}"

    async def drop(self, ref: str, paths: list[str]) -> str:
        page = await self.page()
        loc = await self._locator(page, ref)
        files = []
        for p in paths:
            with open(p, "rb") as fh:
                files.append({"name": os.path.basename(p), "data": base64.b64encode(fh.read()).decode("ascii")})
        js = """(el, files) => {
          const dt = new DataTransfer();
          for (const f of files) {
            const bin = atob(f.data); const arr = new Uint8Array(bin.length);
            for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
            dt.items.add(new File([arr], f.name, {type: 'application/octet-stream'}));
          }
          for (const type of ['dragenter', 'dragover', 'drop']) {
            el.dispatchEvent(new DragEvent(type, {bubbles: true, cancelable: true, dataTransfer: dt}));
          }
          return dt.files.length;
        }"""
        n = await loc.evaluate(js, files)
        return f"Dropped {n} file(s) onto {ref} (synthetic DataTransfer)"

    async def find(self, text: str) -> str:
        page = await self.page()
        js = """(q) => {
          const t = document.body ? document.body.innerText : '';
          const out = []; let i = 0;
          while (out.length < 20) {
            const k = t.indexOf(q, i);
            if (k < 0) break;
            out.push(t.slice(Math.max(0, k - 40), k + q.length + 40).replace(/\\s+/g, ' ').trim());
            i = k + q.length;
          }
          const total = q ? t.split(q).length - 1 : 0;
          return {total, out};
        }"""
        info = await page.evaluate(js, text)
        if not info.get("total"):
            return f"No matches for {text!r} in page text."
        lines = [f"{info['total']} match(es) for {text!r}:"]
        lines += [f"- …{s}…" for s in info.get("out", [])]
        return "\n".join(lines)

    async def network_requests(self, limit: int = 50) -> str:
        page = await self.page()
        entries = self._net.get(id(page), [])
        if not entries:
            return "(no network requests recorded)"
        lines = []
        for e in entries[-limit:]:
            status = e.get("status")
            st = str(status) if status else ("ERR" if e.get("failure") else "…")
            lines.append(f"#{e['index']} {e['method']} {e['url'][:200]} → {st}")
        return "\n".join(lines)

    async def network_request(self, index: int) -> str:
        page = await self.page()
        for e in self._net.get(id(page), []):
            if e["index"] == index:
                return json.dumps(e, ensure_ascii=False, default=str)[:8000]
        raise ValueError(f"no recorded request with index {index} (call browser_network_requests)")

    async def run_code_unsafe(self, code: str) -> str:
        page = await self.page()
        ctx = await self.context()
        ns: dict = {"page": page, "context": ctx, "asyncio": asyncio, "json": json}
        try:
            src = ("async def __winpc_main(page, context):\n"
                   + "\n".join("    " + line for line in code.splitlines()) + "\n")
            exec(compile(src, "<browser_run_code_unsafe>", "exec"), ns)
        except SyntaxError as exc:
            raise ValueError(f"syntax error: {exc}")
        result = await ns["__winpc_main"](page, ctx)
        if result is None:
            return "(ran; no return value)"
        try:
            return json.dumps(result, ensure_ascii=False, default=str)[:8000]
        except Exception:
            return str(result)[:8000]
