"""browser_* MCP tools — Python port of the Playwright MCP tool set (25 tools).

Each tool is a thin wrapper: get the current Tab (with dialog/file-chooser guard) and
delegate to the Tab/Context implementation in tab.py / context.py.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastmcp.utilities.types import Image
from mcp.types import ToolAnnotations

from .errors import BrowserError

_ACT = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=True)
_READ = ToolAnnotations(readOnlyHint=True, openWorldHint=True)


def register_browser_tools(mcp, get_context) -> None:
    """Register the 25 browser_* tools on the FastMCP instance."""

    async def _tab():
        ctx = get_context()
        tab = await ctx.current_tab()
        tab.guard()
        return tab

    @mcp.tool(name="browser_navigate", description="Navigate the current tab to a URL.", annotations=_ACT)
    async def browser_navigate(url: str) -> str:
        tab = await _tab()
        return await tab.race_modal(tab.navigate(url))

    @mcp.tool(name="browser_navigate_back", description="Go back to the previous page in the current tab.", annotations=_ACT)
    async def browser_navigate_back() -> str:
        tab = await _tab()
        return await tab.race_modal(tab.navigate_back())

    @mcp.tool(name="browser_click",
              description="Click an element. target: snapshot ref (e.g. e3) or selector. element: human-readable description. "
                          "doubleClick/button/modifiers optional.",
              annotations=_ACT)
    async def browser_click(target: str, element: str = "", doubleClick: bool = False, button: str = "left",
                            modifiers: list[str] | None = None) -> str:
        tab = await _tab()
        return await tab.race_modal(tab.click(target, element, doubleClick, button, modifiers))

    @mcp.tool(name="browser_type",
              description="Type text into an editable element (fills it). submit=true presses Enter afterwards; "
                          "slowly=true types key by key.",
              annotations=_ACT)
    async def browser_type(target: str, text: str, element: str = "", submit: bool = False, slowly: bool = False) -> str:
        tab = await _tab()
        return await tab.race_modal(tab.type_text(target, text, element, submit, slowly))

    @mcp.tool(name="browser_fill_form",
              description="Fill multiple form controls. fields: [{name, type: textbox|checkbox|radio|combobox|slider, target, value}]. "
                          "target is a snapshot ref or selector.",
              annotations=_ACT)
    async def browser_fill_form(fields: list[dict[str, Any]]) -> str:
        tab = await _tab()
        return await tab.race_modal(tab.fill_form(fields))

    @mcp.tool(name="browser_select_option", description="Select options in a <select> element by value or label.", annotations=_ACT)
    async def browser_select_option(target: str, values: list[str], element: str = "") -> str:
        tab = await _tab()
        return await tab.race_modal(tab.select_option(target, values, element))

    @mcp.tool(name="browser_hover", description="Hover an element.", annotations=_ACT)
    async def browser_hover(target: str, element: str = "") -> str:
        tab = await _tab()
        return await tab.race_modal(tab.hover(target, element))

    @mcp.tool(name="browser_drag", description="Drag an element onto another element (HTML5 drag and drop).", annotations=_ACT)
    async def browser_drag(startTarget: str, endTarget: str, startElement: str = "", endElement: str = "") -> str:
        tab = await _tab()
        return await tab.race_modal(tab.drag(startTarget, endTarget, startElement, endElement))

    @mcp.tool(name="browser_press_key", description="Press a keyboard key, e.g. 'Enter', 'ArrowLeft', 'Escape'.", annotations=_ACT)
    async def browser_press_key(key: str) -> str:
        tab = await _tab()
        return await tab.race_modal(tab.press_key(key))

    @mcp.tool(name="browser_evaluate",
              description="Evaluate a JavaScript expression/function in the page (or on the element when target is given). "
                          "format: json|string|default; optional filename saves the result.",
              annotations=_ACT)
    async def browser_evaluate(function: str, target: str = "", element: str = "", filename: str = "",
                               format: str = "default") -> str:
        tab = await _tab()
        return await tab.race_modal(tab.evaluate(function, target, element, filename, format))

    @mcp.tool(name="browser_take_screenshot",
              description="Take a screenshot (png/jpeg) of the page or of the element at target. Returns the image, or saves "
                          "to filename when given. fullPage/scale(css|device)/omitBackground supported.",
              annotations=_ACT)
    async def browser_take_screenshot(target: str = "", element: str = "", type: str = "png", filename: str = "",
                                      fullPage: bool = False, scale: str = "css",
                                      omitBackground: bool = False) -> Image | str:
        tab = await _tab()
        data = await tab.screenshot(target=target, element=element, shot_type=type, filename=filename,
                                    full_page=fullPage, scale=scale, omit_background=omitBackground)
        if isinstance(data, str):
            return data
        fmt = "jpeg" if (type or "").lower() in ("jpeg", "jpg") else "png"
        return Image(data=data, format=fmt)

    @mcp.tool(name="browser_snapshot",
              description="Accessibility snapshot of the current page as YAML, with [ref=eN] markers for interactive elements. "
                          "Pass a ref/selector as target to snapshot only that subtree; depth limits the tree depth; "
                          "boxes=true adds bounding boxes. Optional filename saves it.",
              annotations=_READ)
    async def browser_snapshot(target: str = "", filename: str = "", depth: int = -1, boxes: bool = False) -> str:
        tab = await _tab()
        text = await tab.page_report("", snapshot=True, target=target, depth=depth, boxes=boxes)
        if filename:
            Path(filename).write_text(text, encoding="utf-8")
            return f"Saved snapshot to {filename}"
        return text

    @mcp.tool(name="browser_wait_for",
              description="Wait for time (seconds), for text to appear, and/or for text to disappear. text/textGone alone "
                          "wait up to `time` seconds (default 15).",
              annotations=_ACT)
    async def browser_wait_for(time: float = 0, text: str = "", textGone: str = "") -> str:
        return await (await _tab()).wait_for(time, text, textGone)

    @mcp.tool(name="browser_close", description="Close the controlled Chrome browser (it is relaunched on next use).", annotations=_ACT)
    async def browser_close() -> str:
        return await get_context().close_browser()
    @mcp.tool(name="browser_handle_dialog",
              description="Accept (accept=true) or dismiss a JavaScript dialog (alert/confirm/prompt). While a dialog is open, "
                          "other tools are blocked. promptText fills prompt dialogs.",
              annotations=_ACT)
    async def browser_handle_dialog(accept: bool, promptText: str = "") -> str:
        tab = await get_context().current_tab()
        return await tab.handle_dialog(accept, promptText)

    @mcp.tool(name="browser_emulate_media",
              description="Emulate media: colorScheme (light|dark|no-preference), reducedMotion (reduce|no-preference), "
                          "forcedColors (active|none), contrast (no-preference|more).",
              annotations=_ACT)
    async def browser_emulate_media(colorScheme: str = "", reducedMotion: str = "", forcedColors: str = "",
                                    contrast: str = "") -> str:
        return await (await _tab()).emulate_media(colorScheme, reducedMotion, forcedColors, contrast)

    @mcp.tool(name="browser_file_upload",
              description="Upload local files into the open file chooser (click the file input first). "
                          "paths=[] clears/cancels the chooser.",
              annotations=_ACT)
    async def browser_file_upload(paths: list[str] | None = None) -> str:
        tab = await get_context().current_tab()
        return await tab.file_upload(paths or [])

    @mcp.tool(name="browser_drop",
              description="Drop files (paths) and/or data {mimeType, text} onto the element at target "
                          "(synthetic dragenter/dragover/drop with a DataTransfer).",
              annotations=_ACT)
    async def browser_drop(target: str, element: str = "", paths: list[str] | None = None,
                           data: dict[str, Any] | None = None) -> str:
        return await (await _tab()).drop(target, paths or [], data)

    @mcp.tool(name="browser_find",
              description="Find text in the page's accessibility snapshot (case-insensitive substring `text`, or `regex` "
                          "such as '/sign in/i'). Returns matching snapshot blocks.",
              annotations=_READ)
    async def browser_find(text: str = "", regex: str = "") -> str:
        return await (await _tab()).find(text, regex)

    @mcp.tool(name="browser_console_messages",
              description="Console messages of the current tab. level: error|warning|info|debug (each level includes more severe ones).",
              annotations=_READ)
    async def browser_console_messages(level: str = "info") -> str:
        return await (await _tab()).console_messages(level)

    @mcp.tool(name="browser_network_requests",
              description="Network requests of the current tab since it was opened: '2. [GET] url (fetch) - 200'. "
                          "static=true includes images/fonts/scripts/styles; filter is a regex on the URL.",
              annotations=_READ)
    async def browser_network_requests(static: bool = False, filter: str = "", filename: str = "") -> str:
        tab = await _tab()
        text = await tab.network_requests(static, filter)
        if filename:
            Path(filename).write_text(text, encoding="utf-8")
            return f"Saved network log to {filename}"
        return text

    @mcp.tool(name="browser_network_request",
              description="Details for one recorded request (index from browser_network_requests). "
                          "part: request|response|body (empty = request+response).",
              annotations=_READ)
    async def browser_network_request(index: int, part: str = "", filename: str = "") -> str:
        tab = await _tab()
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
        tab = await _tab()
        if filename and not code:
            code = Path(filename).read_text(encoding="utf-8")
        return await tab.run_code(code)

    @mcp.tool(name="browser_tabs",
              description="Tabs: action=list (default), new (optional url), select (by index), close (by index, default current).",
              annotations=_ACT)
    async def browser_tabs(action: str = "list", index: int = -1, url: str = "") -> str:
        return await get_context().tabs(action, index, url)

    @mcp.tool(name="browser_resize", description="Resize the Chrome window to width x height (pixels).", annotations=_ACT)
    async def browser_resize(width: int, height: int) -> str:
        return await get_context().resize(width, height)
