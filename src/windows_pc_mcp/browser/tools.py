"""browser_* MCP tools — 25 tools (Playwright MCP tool surface) in Python.

Every tool is serialized on the single shared Chrome via BrowserContext.lock,
returns early with a modal notice when a dialog/file chooser pops up, and gets the
current tab with the dialog/file-chooser guard applied.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
import tempfile
import time
from typing import Any
import uuid

from fastmcp.utilities.types import Image
from mcp.types import ToolAnnotations

from .errors import BrowserError

_ACT = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=True)
_READ = ToolAnnotations(readOnlyHint=True, openWorldHint=True)


def _auto_shot_path(typ: str) -> str:
    ext = "jpg" if (typ or "").lower() in ("jpeg", "jpg") else "png"
    d = Path(tempfile.gettempdir()) / "windows-pc-mcp-shots"
    d.mkdir(parents=True, exist_ok=True)
    return str(d / f"shot-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:5]}.{ext}")


def register_browser_tools(mcp, get_context) -> None:
    """Register the 25 browser_* tools on the FastMCP instance."""

    @asynccontextmanager
    async def _locked(need_tab: bool = True, skip_guard: bool = False):
        ctx = get_context()
        async with ctx.lock:
            tab = None
            if need_tab:
                tab = await ctx.current_tab()
            else:
                try:
                    tab = await ctx.current_tab(create=False)
                except BrowserError:
                    tab = None
            if tab is not None and not skip_guard:
                tab.guard()
            yield ctx, tab

    @mcp.tool(name="browser_navigate", description="Navigate the current tab to a URL.", annotations=_ACT)
    async def browser_navigate(url: str) -> str:
        async with _locked() as (ctx, tab):
            return await tab.race_modal(tab.navigate(url))

    @mcp.tool(name="browser_navigate_back", description="Go back to the previous page in the current tab.", annotations=_ACT)
    async def browser_navigate_back() -> str:
        async with _locked() as (ctx, tab):
            return await tab.race_modal(tab.navigate_back())

    @mcp.tool(name="browser_click",
              description="Click an element. target: snapshot ref (e.g. e3) or selector. element: human-readable description. "
                          "doubleClick/button/modifiers optional.",
              annotations=_ACT)
    async def browser_click(target: str, element: str = "", doubleClick: bool = False, button: str = "left",
                            modifiers: list[str] | None = None) -> str:
        async with _locked() as (ctx, tab):
            return await tab.race_modal(tab.click(target, element, doubleClick, button, modifiers))

    @mcp.tool(name="browser_type",
              description="Type text into an editable element (fills it). submit=true presses Enter afterwards; "
                          "slowly=true types key by key.",
              annotations=_ACT)
    async def browser_type(target: str, text: str, element: str = "", submit: bool = False, slowly: bool = False) -> str:
        async with _locked() as (ctx, tab):
            return await tab.race_modal(tab.type_text(target, text, element, submit, slowly))

    @mcp.tool(name="browser_fill_form",
              description="Fill multiple form controls. fields: [{name, type: textbox|checkbox|radio|combobox|slider, target, value}]. "
                          "target is a snapshot ref or selector.",
              annotations=_ACT)
    async def browser_fill_form(fields: list[dict[str, Any]]) -> str:
        async with _locked() as (ctx, tab):
            return await tab.race_modal(tab.fill_form(fields))

    @mcp.tool(name="browser_select_option", description="Select options in a <select> element by value or label.", annotations=_ACT)
    async def browser_select_option(target: str, values: list[str], element: str = "") -> str:
        async with _locked() as (ctx, tab):
            return await tab.race_modal(tab.select_option(target, values, element))

    @mcp.tool(name="browser_hover", description="Hover an element.", annotations=_ACT)
    async def browser_hover(target: str, element: str = "") -> str:
        async with _locked() as (ctx, tab):
            return await tab.race_modal(tab.hover(target, element))

    @mcp.tool(name="browser_drag", description="Drag an element onto another element (HTML5 drag and drop).", annotations=_ACT)
    async def browser_drag(startTarget: str, endTarget: str, startElement: str = "", endElement: str = "") -> str:
        async with _locked() as (ctx, tab):
            return await tab.race_modal(tab.drag(startTarget, endTarget, startElement, endElement))

    @mcp.tool(name="browser_press_key", description="Press a keyboard key, e.g. 'Enter', 'ArrowLeft', 'Escape'.", annotations=_ACT)
    async def browser_press_key(key: str) -> str:
        async with _locked() as (ctx, tab):
            return await tab.race_modal(tab.press_key(key))

    @mcp.tool(name="browser_evaluate",
              description="Evaluate a JavaScript expression/function in the page (or on the element when target is given). "
                          "format: json|string|default; optional filename saves the result.",
              annotations=_ACT)
    async def browser_evaluate(function: str, target: str = "", element: str = "", filename: str = "",
                               format: str = "default") -> str:
        async with _locked() as (ctx, tab):
            return await tab.race_modal(tab.evaluate(function, target, element, filename, format))

    @mcp.tool(name="browser_take_screenshot",
              description="Take a screenshot of the page or of the element at target. Defaults are token-friendly: "
                          "jpeg quality 60, max_width 1280, and the image is written to a temp file and only its path is "
                          "returned (return_mode='file'). Pass return_mode='inline' to embed the image as content, or "
                          "filename=... to save to a chosen path. fullPage/scale(css|device)/omitBackground supported.",
              annotations=_ACT)
    async def browser_take_screenshot(target: str = "", element: str = "", type: str = "jpeg", filename: str = "",
                                      fullPage: bool = False, scale: str = "css", omitBackground: bool = False,
                                      return_mode: str = "file", quality: int = 60,
                                      max_width: int = 1280) -> Image | str:
        typ = (type or "jpeg").lower()
        mode = (return_mode or "file").lower()
        save_to = filename
        if not save_to and mode != "inline":
            save_to = _auto_shot_path(typ)
        async with _locked() as (ctx, tab):
            data = await tab.screenshot(target=target, element=element, shot_type=typ, filename=save_to,
                                        full_page=fullPage, scale=scale, omit_background=omitBackground,
                                        quality=quality, max_width=max_width)
        if isinstance(data, str):
            if not filename and save_to:
                data += " (return_mode=file default; pass return_mode=\"inline\" to embed the image)"
            return data
        fmt = "jpeg" if typ in ("jpeg", "jpg") else "png"
        return Image(data=data, format=fmt)

    @mcp.tool(name="browser_snapshot",
              description="Accessibility snapshot of the current page as YAML, with [ref=eN] markers for interactive elements. "
                          "Pass a ref/selector as target to snapshot only that subtree; depth limits the tree depth; "
                          "boxes=true adds bounding boxes. Output is clipped to max_chars (default 8000; 0 = unlimited). "
                          "filename saves the complete snapshot to disk instead of returning it.",
              annotations=_READ)
    async def browser_snapshot(target: str = "", filename: str = "", depth: int = -1, boxes: bool = False,
                               max_chars: int = 8000) -> str:
        want_chars = 0 if filename else max_chars
        async with _locked() as (ctx, tab):
            text = await tab.page_report("", snapshot=True, target=target, depth=depth, boxes=boxes,
                                         max_chars=want_chars, dedupe=False)
        if filename:
            Path(filename).write_text(text, encoding="utf-8")
            return f"Saved snapshot to {filename}"
        return text

    @mcp.tool(name="browser_wait_for",
              description="Wait for time (seconds), for text to appear, and/or for text to disappear. text/textGone alone "
                          "wait up to `time` seconds (default 15).",
              annotations=_ACT)
    async def browser_wait_for(time: float = 0, text: str = "", textGone: str = "") -> str:
        async with _locked() as (ctx, tab):
            return await tab.wait_for(time, text, textGone)

    @mcp.tool(name="browser_close", description="Close the controlled Chrome browser (it is relaunched on next use).", annotations=_ACT)
    async def browser_close() -> str:
        async with _locked(need_tab=False) as (ctx, tab):
            return await ctx.close_browser()

    @mcp.tool(name="browser_handle_dialog",
              description="Accept (accept=true) or dismiss a JavaScript dialog (alert/confirm/prompt). While a dialog is open, "
                          "other tools are blocked. promptText fills prompt dialogs.",
              annotations=_ACT)
    async def browser_handle_dialog(accept: bool, promptText: str = "") -> str:
        async with _locked(need_tab=False, skip_guard=True) as (ctx, tab):
            tab = tab or await ctx.current_tab()
            return await tab.handle_dialog(accept, promptText)

    @mcp.tool(name="browser_emulate_media",
              description="Emulate media: colorScheme (light|dark|no-preference), reducedMotion (reduce|no-preference), "
                          "forcedColors (active|none), contrast (no-preference|more).",
              annotations=_ACT)
    async def browser_emulate_media(colorScheme: str = "", reducedMotion: str = "", forcedColors: str = "",
                                    contrast: str = "") -> str:
        async with _locked() as (ctx, tab):
            return await tab.emulate_media(colorScheme, reducedMotion, forcedColors, contrast)

    @mcp.tool(name="browser_file_upload",
              description="Upload local files into the open file chooser (click the file input first). "
                          "paths=[] clears/cancels the chooser.",
              annotations=_ACT)
    async def browser_file_upload(paths: list[str] | None = None) -> str:
        async with _locked(need_tab=False, skip_guard=True) as (ctx, tab):
            tab = tab or await ctx.current_tab()
            return await tab.file_upload(paths or [])

    @mcp.tool(name="browser_drop",
              description="Drop files (paths) and/or data {mimeType, text} onto the element at target "
                          "(synthetic dragenter/dragover/drop with a DataTransfer).",
              annotations=_ACT)
    async def browser_drop(target: str, element: str = "", paths: list[str] | None = None,
                           data: dict[str, Any] | None = None) -> str:
        async with _locked() as (ctx, tab):
            return await tab.drop(target, paths or [], data)

    @mcp.tool(name="browser_find",
              description="Find text in the page's accessibility snapshot (case-insensitive substring `text`, or `regex` "
                          "such as '/sign in/i'). Returns matching snapshot blocks.",
              annotations=_READ)
    async def browser_find(text: str = "", regex: str = "") -> str:
        async with _locked() as (ctx, tab):
            return await tab.find(text, regex)

    @mcp.tool(name="browser_console_messages",
              description="Console messages of the current tab. level: error|warning|info|debug (each level includes more severe ones). "
                          "Returns the last limit messages (default 50; 0 = all), collapses consecutive identical lines as (xN), "
                          "and clips each message text to 500 chars.",
              annotations=_READ)
    async def browser_console_messages(level: str = "info", limit: int = 50) -> str:
        async with _locked() as (ctx, tab):
            return await tab.console_messages(level, limit)

    @mcp.tool(name="browser_network_requests",
              description="Network requests of the current tab since it was opened: '#2 [GET] url (fetch) - 200'. "
                          "static=true includes images/fonts/scripts/styles; filter is a regex on the URL. "
                          "Returns the last limit matching requests (default 30; 0 = all; filename saves the full list to disk).",
              annotations=_READ)
    async def browser_network_requests(static: bool = False, filter: str = "", filename: str = "",
                                       limit: int = 30) -> str:
        async with _locked() as (ctx, tab):
            text = await tab.network_requests(static, filter, 0 if filename else limit)
        if filename:
            Path(filename).write_text(text, encoding="utf-8")
            return f"Saved network log to {filename}"
        return text

    @mcp.tool(name="browser_network_request",
              description="Details for one recorded request (index from browser_network_requests). "
                          "part: request|response|body (empty = request+response).",
              annotations=_READ)
    async def browser_network_request(index: int, part: str = "", filename: str = "") -> str:
        async with _locked() as (ctx, tab):
            text = await tab.network_request(index, part)
        if filename:
            Path(filename).write_text(text, encoding="utf-8")
            return f"Saved request #{index} to {filename}"
        return text

    @mcp.tool(name="browser_run_code_unsafe",
              description="Run trusted Python code against this browser. The code is the body of "
                          "`async def f(page, tab, context)` — `page` is the Playwright async Page, `tab` this Tab, "
                          "`context` the BrowserContext; `await` works; `return` a value. Dangerous: trusted callers only. "
                          "code or filename (read code from a file).",
              annotations=_ACT)
    async def browser_run_code_unsafe(code: str = "", filename: str = "") -> str:
        async with _locked() as (ctx, tab):
            if filename and not code:
                code = Path(filename).read_text(encoding="utf-8")
            return await tab.run_code(code)

    @mcp.tool(name="browser_tabs",
              description="Tabs: action=list (default), new (optional url), select (by index), close (by index, default current).",
              annotations=_ACT)
    async def browser_tabs(action: str = "list", index: int = -1, url: str = "") -> str:
        async with _locked(need_tab=False) as (ctx, tab):
            return await ctx.tabs(action, index, url)

    @mcp.tool(name="browser_resize", description="Resize the Chrome window to width x height (pixels).", annotations=_ACT)
    async def browser_resize(width: int, height: int) -> str:
        async with _locked(need_tab=False) as (ctx, tab):
            return await ctx.resize(width, height)

    @mcp.tool(name="browser_batch",
              description="Run several browser actions in one call and get one final snapshot: "
                          "steps=[{action, ...args}] or [{action, args:{...}}]. Actions: navigate, navigate_back, "
                          "click, type, fill_form, select_option, hover, drag, press_key, evaluate, wait_for. "
                          "Stops at the first dialog/error (returns the modal state or error).",
              annotations=_ACT)
    async def browser_batch(steps: list[dict[str, Any]]) -> str:
        async with _locked() as (ctx, tab):
            return await tab.batch(steps)
