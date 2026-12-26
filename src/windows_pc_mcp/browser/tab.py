"""browser.tab — one Chrome tab (Playwright Page) and its per-tab state.

Port of the Playwright MCP "Tab" concept to Python:
  * snapshot refs come from Playwright's ARIA snapshot in AI mode (e1, e2, ...) and
    are resolved again with page.get_by_ref()
  * modal state: a JS dialog / file chooser blocks other tools until it is handled
  * console messages and network requests are recorded per tab
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import re
from typing import Any

from playwright.async_api import (
    Dialog,
    Error as PwError,
    FileChooser,
    Locator,
    Page,
    Response as PwResponse,
)

from .errors import BrowserError

_REF_RE = re.compile(r"^(?:f\d+)?e\d+$")
_STATIC_TYPES = {"image", "font", "stylesheet", "script", "media"}

_CONSOLE_ORDER = {"debug": 0, "info": 1, "warning": 2, "error": 3}


def _compile_regex(pattern: str) -> re.Pattern:
    p = pattern.strip()
    m = re.match(r"^/(.*)/([ims]*)$", p)
    try:
        if m:
            flags = 0
            if "i" in m.group(2):
                flags |= re.I
            if "s" in m.group(2):
                flags |= re.S
            return re.compile(m.group(1), flags)
        return re.compile(p, re.I)
    except re.error as e:
        raise BrowserError(f"invalid regex {pattern!r}: {e}")


class Tab:
    def __init__(self, page: Page, owner: Any) -> None:
        self.page = page
        self.owner = owner            # BrowserContext
        self.console: list[dict] = []
        self.requests: list[dict] = []
        self._req_by_id: dict[int, dict] = {}
        self._req_seq = 0
        self._req_max = 1000
        self.dialog: Dialog | None = None
        self.file_chooser: FileChooser | None = None
        self._dialog_event = asyncio.Event()
        self._chooser_event = asyncio.Event()

        page.on("console", self._on_console)
        page.on("dialog", self._on_dialog)
        page.on("filechooser", self._on_filechooser)
        page.on("request", self._on_request)
        page.on("response", self._on_response)
        page.on("requestfailed", self._on_request_failed)

    # ------------------------------------------------------------------ events
    def _on_console(self, msg: Any) -> None:
        try:
            loc = msg.location or {}
            if not isinstance(loc, dict):
                loc = {"url": str(loc)}
            self.console.append({
                "type": str(getattr(msg, "type", "log")),
                "text": str(getattr(msg, "text", ""))[:4000],
                "url": str(loc.get("url", ""))[:500],
                "line": loc.get("lineNumber"),
            })
            if len(self.console) > 1000:
                self.console = self.console[-1000:]
        except Exception:
            pass

    def _on_dialog(self, dialog: Dialog) -> None:
        self.dialog = dialog
        self._dialog_event.set()

    def _on_filechooser(self, chooser: FileChooser) -> None:
        self.file_chooser = chooser
        self._chooser_event.set()

    # ---- modal-state racing: return early when a dialog/file chooser pops up ----
    def _modal_text(self, kind: str) -> str:
        lines = ["### Modal state"]
        if kind == "dialog" and self.dialog is not None:
            d = self.dialog
            try:
                dtype = d.type
            except Exception:
                dtype = "dialog"
            try:
                dmsg = d.message
            except Exception:
                dmsg = ""
            lines.append(f'- [{dtype}] dialog with message "{dmsg}": handle via browser_handle_dialog')
        elif self.file_chooser is not None:
            lines.append("- File chooser opened: handle via browser_file_upload")
        lines.append("")
        lines.append("(The action that opened this dialog was interrupted; handle the modal, then continue.)")
        return "\n".join(lines)

    async def race_modal(self, coro):
        """Await an action, but return a modal notice as soon as a dialog/file chooser appears."""
        self._dialog_event.clear()
        self._chooser_event.clear()
        task = asyncio.ensure_future(coro)
        wd = asyncio.ensure_future(self._dialog_event.wait())
        wc = asyncio.ensure_future(self._chooser_event.wait())
        try:
            done, _ = await asyncio.wait({task, wd, wc}, return_when=asyncio.FIRST_COMPLETED)
            if task in done:
                return task.result()
            task.cancel()
            try:
                await task
            except BaseException:
                pass
            if self._dialog_event.is_set():
                return self._modal_text("dialog")
            return self._modal_text("file")
        finally:
            for w in (wd, wc):
                if not w.done():
                    w.cancel()

    def _net_entry(self, request: Any) -> dict:
        rid = id(request)
        ent = self._req_by_id.get(rid)
        if ent is not None:
            return ent
        self._req_seq += 1
        ent: dict[str, Any] = {
            "index": self._req_seq,
            "method": request.method,
            "url": request.url,
            "resource_type": request.resource_type,
            "status": None,
            "ok": None,
            "failure": None,
            "request_headers": {},
            "response_headers": {},
            "post_data": None,
            "_req_id": rid,
            "_response": None,
        }
        try:
            ent["request_headers"] = dict(request.headers)
        except Exception:
            pass
        try:
            post = request.post_data
            if post:
                ent["post_data"] = str(post)[:8000]
        except Exception:
            pass
        self.requests.append(ent)
        self._req_by_id[rid] = ent
        while len(self.requests) > self._req_max:
            old = self.requests.pop(0)
            self._req_by_id.pop(old.get("_req_id"), None)
            old["_response"] = None
            old.clear()
        return ent

    def _on_request(self, request: Any) -> None:
        try:
            self._net_entry(request)
        except Exception:
            pass

    def _on_response(self, response: PwResponse) -> None:
        try:
            ent = self._net_entry(response.request)
            ent["status"] = response.status
            ent["ok"] = response.ok
            ent["_response"] = response
            try:
                ent["response_headers"] = dict(response.headers)
            except Exception:
                pass
        except Exception:
            pass

    def _on_request_failed(self, request: Any) -> None:
        try:
            self._net_entry(request)["failure"] = request.failure
        except Exception:
            pass

    # ----------------------------------------------------------- state helpers
    def guard(self, clear: str = "") -> None:
        """Raise if a modal state blocks tools (clear='dialog'/'file' when handling it)."""
        if self.dialog is not None and clear != "dialog":
            raise BrowserError(
                f"Tool blocked: a {self.dialog.type} dialog is open ({self.dialog.message!r}). "
                "Call browser_handle_dialog(accept=true|false) first."
            )
        if self.file_chooser is not None and clear != "file":
            raise BrowserError(
                "Tool blocked: a file chooser is open. Call browser_file_upload(paths=[...]) "
                "(or paths=[] to cancel) first."
            )

    async def title(self) -> str:
        try:
            return await self.page.title()
        except Exception:
            return ""

    def target_locator(self, target: str) -> Locator:
        target = (target or "").strip()
        if not target:
            raise BrowserError("target is required: a snapshot ref (e.g. e3) or a selector")
        if _REF_RE.match(target):
            try:
                return self.page.get_by_ref(target)
            except Exception as e:
                raise BrowserError(f"unknown ref {target!r} (take a fresh browser_snapshot): {e}")
        return self.page.locator(target).first

    async def aria_snapshot(self, target: str = "", depth: int = -1, boxes: bool = False) -> str:
        kw: dict[str, Any] = {"mode": "ai"}
        if depth is not None and depth >= 0:
            kw["depth"] = int(depth)
        if boxes:
            kw["boxes"] = True
        if target:
            loc = self.target_locator(target)
            try:
                return await loc.aria_snapshot(**{k: v for k, v in kw.items() if k in ("mode", "depth", "boxes")})
            except TypeError:
                return await loc.aria_snapshot(**{k: v for k, v in kw.items() if k in ("depth", "boxes")})
        try:
            return await self.page.aria_snapshot(**{k: v for k, v in kw.items() if k in ("mode", "depth", "boxes")})
        except TypeError:
            return await self.page.aria_snapshot(**{k: v for k, v in kw.items() if k in ("depth", "boxes")})

    async def page_report(self, result: str = "", *, snapshot: bool = True, target: str = "",
                          depth: int = -1, boxes: bool = False) -> str:
        """Compose: <result> + ### Page - URL/Title + optional ### Page Snapshot yaml."""
        lines: list[str] = []
        if result:
            lines += [result.strip(), ""]
        lines += ["### Page", f"- Page URL: {self.page.url}", f"- Page Title: {await self.title()}"]
        if snapshot:
            try:
                snap = await self.aria_snapshot(target=target, depth=depth, boxes=boxes)
            except Exception as e:
                snap = f"(snapshot failed: {e})"
            lines += ["- Page Snapshot:", "```yaml", snap.strip(), "```"]
        return "\n".join(lines)

    async def wait_for_completion(self) -> None:
        """Best-effort settle after an action (navigation / rendering)."""
        try:
            await self.page.wait_for_load_state("load", timeout=4000)
        except Exception:
            pass
        await asyncio.sleep(0.1)
    # ----- actions ----------------------------------------------------------
    async def navigate(self, url: str) -> str:
        resp = await self.page.goto(url, wait_until="domcontentloaded", timeout=30000)
        try:
            await self.page.wait_for_load_state("load", timeout=6000)
        except Exception:
            pass
        code = f" (HTTP {resp.status})" if resp is not None else ""
        return await self.page_report(f"Navigated to {url}{code}")

    async def navigate_back(self) -> str:
        await self.page.go_back(wait_until="domcontentloaded", timeout=15000)
        try:
            await self.page.wait_for_load_state("load", timeout=4000)
        except Exception:
            pass
        return await self.page_report("Navigated back")

    async def click(self, target: str, element: str = "", double_click: bool = False,
                    button: str = "left", modifiers: list[str] | None = None) -> str:
        loc = self.target_locator(target)
        kw: dict[str, Any] = {"timeout": 8000}
        if double_click:
            kw["click_count"] = 2
        if button and button != "left":
            kw["button"] = button
        if modifiers:
            kw["modifiers"] = list(modifiers)
        await loc.click(**kw)
        await self.wait_for_completion()
        return await self.page_report(f"Clicked {target}")

    async def type_text(self, target: str, text: str, element: str = "",
                        submit: bool = False, slowly: bool = False) -> str:
        loc = self.target_locator(target)
        if slowly:
            await loc.press_sequentially(text, timeout=30000)
        else:
            await loc.fill(text, timeout=8000)
        if submit:
            await loc.press("Enter")
        await self.wait_for_completion()
        suffix = " and pressed Enter" if submit else ""
        return await self.page_report(f"Typed {text!r} into {target}{suffix}")

    async def _select(self, loc: Locator, values: list[str]) -> None:
        try:
            await loc.select_option(value=values, timeout=8000)
        except PwError:
            await loc.select_option(label=values, timeout=8000)

    async def fill_form(self, fields: list[dict]) -> str:
        done: list[str] = []
        for f in fields or []:
            ftype = str(f.get("type") or "").lower()
            target = str(f.get("target") or "")
            value = str(f.get("value") or "")
            loc = self.target_locator(target)
            if ftype == "checkbox":
                if value.lower() in ("true", "1", "yes"):
                    await loc.check(timeout=8000)
                else:
                    await loc.uncheck(timeout=8000)
            elif ftype == "radio":
                if value.lower() in ("true", "1", "yes", ""):
                    await loc.check(timeout=8000)
            elif ftype == "combobox":
                await self._select(loc, [value])
            elif ftype == "slider":
                await loc.evaluate(
                    "(el, v) => { el.value = v;"
                    " el.dispatchEvent(new Event('input', {bubbles: true}));"
                    " el.dispatchEvent(new Event('change', {bubbles: true})); }",
                    value,
                )
            else:
                await loc.fill(value, timeout=8000)
            done.append(str(f.get("name") or target))
        await self.wait_for_completion()
        return await self.page_report("Filled: " + ", ".join(done))

    async def select_option(self, target: str, values: list[str], element: str = "") -> str:
        loc = self.target_locator(target)
        await self._select(loc, [str(v) for v in values])
        await self.wait_for_completion()
        return await self.page_report(f"Selected {values} in {target}")

    async def hover(self, target: str, element: str = "") -> str:
        await self.target_locator(target).hover(timeout=8000)
        await self.wait_for_completion()
        return await self.page_report(f"Hovered {target}")

    async def drag(self, start_target: str, end_target: str,
                   start_element: str = "", end_element: str = "") -> str:
        src = self.target_locator(start_target)
        dst = self.target_locator(end_target)
        await src.drag_to(dst, timeout=15000)
        await self.wait_for_completion()
        return await self.page_report(f"Dragged {start_target} to {end_target}")

    async def press_key(self, key: str) -> str:
        await self.page.keyboard.press(key)
        await self.wait_for_completion()
        return await self.page_report(f"Pressed {key}")
    async def evaluate(self, function: str, target: str = "", element: str = "",
                       filename: str = "", format: str = "default") -> str:
        if target:
            result = await self.target_locator(target).evaluate(function)
        else:
            result = await self.page.evaluate(function)
        if format == "json":
            text = json.dumps(result, ensure_ascii=False, default=str)
        elif format == "string":
            text = str(result)
        else:
            text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)
        text = text or ""
        if filename:
            with open(filename, "w", encoding="utf-8") as fh:
                fh.write(text)
            return f"Saved evaluation result ({len(text)} chars) to {filename}"
        return text[:20000] or "(empty result)"

    async def screenshot(self, target: str = "", element: str = "", shot_type: str = "png",
                         filename: str = "", full_page: bool = False,
                         scale: str = "css", omit_background: bool = False) -> bytes | str:
        typ = (shot_type or "png").lower()
        if typ not in ("png", "jpeg"):
            typ = "png"
        kw: dict[str, Any] = {"type": typ, "timeout": 15000}
        if filename:
            kw["path"] = filename
        if target:
            data = await self.target_locator(target).screenshot(**{k: v for k, v in kw.items() if k != "full_page"})
        else:
            if full_page:
                kw["full_page"] = True
            if omit_background and typ == "png":
                kw["omit_background"] = True
            if scale == "device":
                kw["scale"] = "device"
            data = await self.page.screenshot(**kw)
        if filename:
            return f"Screenshot saved to {filename}"
        return data

    async def wait_for(self, time: float = 0, text: str = "", text_gone: str = "") -> str:
        limit = min(float(time or 0), 30.0)
        timeout_ms = int(limit * 1000) if limit else 15000
        futs = []
        if text:
            futs.append(asyncio.ensure_future(
                self.page.get_by_text(text).first.wait_for(state="visible", timeout=timeout_ms)))
        if text_gone:
            futs.append(asyncio.ensure_future(
                self.page.get_by_text(text_gone).first.wait_for(state="hidden", timeout=timeout_ms)))
        if futs:
            done, pending = await asyncio.wait(futs, timeout=timeout_ms / 1000, return_when=asyncio.FIRST_COMPLETED)
            for p in pending:
                p.cancel()
            errs = [f.exception() for f in done if not f.cancelled() and f.exception()]
            if done and not errs:
                note = "matched"
            else:
                note = "timed out"
        else:
            if limit:
                await asyncio.sleep(limit)
            note = "slept"
        return f"Waited ({note}; time={time}, text={text!r}, textGone={text_gone!r})."

    async def handle_dialog(self, accept: bool, prompt_text: str = "") -> str:
        dialog = self.dialog
        if dialog is None:
            raise BrowserError("No dialog is open.")
        self.dialog = None
        self._dialog_event.clear()
        message = f"{dialog.type}: {dialog.message}"[:400]
        try:
            if accept:
                await (dialog.accept(prompt_text) if prompt_text else dialog.accept())
            else:
                await dialog.dismiss()
        except Exception as exc:
            raise BrowserError(f"handling the dialog failed: {exc}") from exc
        await self.wait_for_completion()
        return await self.page_report(f"{'Accepted' if accept else 'Dismissed'} dialog ({message})")

    async def file_upload(self, paths: list[str] | None = None) -> str:
        paths = [os.path.abspath(os.path.expanduser(p)) for p in (paths or []) if p]
        missing = [p for p in paths if not os.path.isfile(p)]
        if missing:
            raise BrowserError("file(s) not found: " + ", ".join(missing))
        chooser = self.file_chooser
        if chooser is None:
            raise BrowserError(
                "No file chooser is open. Click the file input first (browser_click), then call browser_file_upload.")
        self.file_chooser = None
        self._chooser_event.clear()
        await chooser.set_files(paths)
        if not paths:
            return "Cancelled the file chooser (no files set)."
        return await self.page_report(f"Uploaded {len(paths)} file(s): " + ", ".join(paths))

    async def drop(self, target: str, paths: list[str] | None = None,
                   data: dict | None = None, element: str = "") -> str:
        loc = self.target_locator(target)
        files = []
        for p in paths or []:
            ap = os.path.abspath(os.path.expanduser(p))
            if not os.path.isfile(ap):
                raise BrowserError(f"file not found: {p}")
            with open(ap, "rb") as fh:
                files.append({"name": os.path.basename(ap), "b64": base64.b64encode(fh.read()).decode("ascii")})
        payload = {"files": files, "data": None}
        if data:
            payload["data"] = {"mimeType": str(data.get("mimeType") or "text/plain"), "text": str(data.get("text") or "")}
        js = """(el, p) => {
          const dt = new DataTransfer();
          for (const f of p.files) {
            const bin = atob(f.b64); const arr = new Uint8Array(bin.length);
            for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
            dt.items.add(new File([arr], f.name, {type: 'application/octet-stream'}));
          }
          if (p.data) dt.setData(p.data.mimeType, p.data.text);
          for (const t of ['dragenter', 'dragover', 'drop'])
            el.dispatchEvent(new DragEvent(t, {bubbles: true, cancelable: true, dataTransfer: dt}));
          return dt.files.length;
        }"""
        count = await loc.evaluate(js, payload)
        await self.wait_for_completion()
        return await self.page_report(f"Dropped {count} file(s) onto {target}" + (" with data" if data else ""))
    async def find(self, text: str = "", regex: str = "") -> str:
        if not text and not regex:
            raise BrowserError("pass text or regex")
        snap = await self.aria_snapshot()
        lines = snap.splitlines()
        rx = _compile_regex(regex) if regex else None
        needle = (text or "").lower()
        hits = []
        for i, line in enumerate(lines):
            if (rx and rx.search(line)) or (not rx and needle in line.lower()):
                hits.append(i)
        if not hits:
            return f"No matches for {text or regex!r}."
        blocks: list[str] = []
        covered = set()
        for i in hits[:20]:
            lo, hi = max(0, i - 2), min(len(lines), i + 3)
            if all(j in covered for j in range(lo, hi)):
                continue
            covered.update(range(lo, hi))
            blocks.append("\n".join(lines[lo:hi]))
        return f"Found {len(hits)} match(es):\n\n" + "\n\n---\n\n".join(blocks)

    async def console_messages(self, level: str = "info") -> str:
        order = {"debug": 0, "info": 1, "warning": 2, "error": 3}
        lvl = (level or "info").lower()
        if lvl == "warn":
            lvl = "warning"
        if lvl == "log":
            lvl = "info"
        min_sev = order.get(lvl, 1)

        def severity(kind: str) -> int:
            k = (kind or "").lower()
            if k in ("error", "assert"):
                return 3
            if k == "warning":
                return 2
            if k in ("info", "log"):
                return 1
            return 0

        picked = [m for m in self.console if severity(m["type"]) >= min_sev]
        if not picked:
            return f"(no console messages at level {lvl!r} or more severe)"
        lines = []
        for m in picked[-100:]:
            where = f" ({m.get('url')}:{m.get('line')})" if m.get("url") else ""
            lines.append(f"[{m['type']}] {m['text']}{where}")
        return "\n".join(lines)

    async def network_requests(self, static: bool = False, filter: str = "") -> str:
        rx = _compile_regex(filter) if filter else None
        out = []
        for e in self.requests:
            if not static and e.get("resource_type") in _STATIC_TYPES:
                continue
            if rx and not rx.search(e.get("url", "")):
                continue
            status = e.get("status")
            if status is not None:
                st = str(status)
            elif e.get("failure"):
                st = f"FAILED ({e['failure']})"
            else:
                st = "PENDING"
            out.append(f"#{e['index']} [{e['method']}] {e['url']} ({e.get('resource_type', '')}) - {st}")
        return "\n".join(out) or "(no network requests)"

    async def network_request(self, index: int, part: str = "") -> str:
        entry = next((e for e in self.requests if e["index"] == index), None)
        if entry is None:
            raise BrowserError(f"No recorded request with index {index} (see browser_network_requests).")
        want = (part or "").lower()
        doc: dict[str, Any] = {
            "index": entry["index"], "method": entry["method"], "url": entry["url"],
            "resourceType": entry.get("resource_type"), "status": entry.get("status"),
            "failure": entry.get("failure"),
        }
        if want in ("", "all", "request"):
            doc["request"] = {"headers": entry.get("request_headers") or {}, "postData": entry.get("post_data")}
        if want in ("", "all", "response"):
            doc["response"] = {"status": entry.get("status"), "headers": entry.get("response_headers") or {}}
        if want in ("all", "body"):
            resp = entry.get("_response")
            if resp is None:
                raise BrowserError("No response captured for this request.")
            try:
                cl = (entry.get("response_headers") or {}).get("content-length")
                if cl and cl.isdigit() and int(cl) > 1_000_000:
                    doc["body"] = f"(skipped: response too large, Content-Length {cl})"
                else:
                    body = (await resp.body())[:5000]
                    doc["body"] = body.decode("utf-8", "replace")
            except Exception as exc:
                doc["body"] = f"(unavailable: {exc})"
        return json.dumps(doc, ensure_ascii=False, default=str)[:12000]

    async def emulate_media(self, color_scheme: str = "", reduced_motion: str = "",
                            forced_colors: str = "", contrast: str = "") -> str:
        kw: dict[str, Any] = {}
        if color_scheme:
            kw["color_scheme"] = color_scheme
        if reduced_motion:
            kw["reduced_motion"] = reduced_motion
        if forced_colors:
            kw["forced_colors"] = forced_colors
        if contrast:
            kw["contrast"] = contrast
        if not kw:
            kw = {"color_scheme": "no-preference", "reduced_motion": "no-preference",
                  "forced_colors": "none"}
        try:
            await self.page.emulate_media(**kw)
        except TypeError:
            for k in ("contrast", "forced_colors"):
                kw.pop(k, None)
            await self.page.emulate_media(**kw)
        return f"Emulated media: {kw}"

    async def run_code(self, code: str) -> str:
        if not code:
            raise BrowserError("code is required")
        ns: dict[str, Any] = {"page": self.page, "tab": self, "context": self.owner,
                              "asyncio": asyncio, "json": json}
        src = "async def __winpc_run(page, tab, context):\n" + "\n".join(
            "    " + line for line in code.splitlines()) + "\n"
        try:
            exec(compile(src, "<browser_run_code_unsafe>", "exec"), ns)
        except SyntaxError as exc:
            raise BrowserError(f"syntax error in code: {exc}") from exc
        result = await ns["__winpc_run"](self.page, self, self.owner)
        if result is None:
            return "(ran; no return value)"
        if isinstance(result, str):
            return result[:12000]
        try:
            return json.dumps(result, ensure_ascii=False, default=str)[:12000]
        except Exception:
            return str(result)[:12000]
