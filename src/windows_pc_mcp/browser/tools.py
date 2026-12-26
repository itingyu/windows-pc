"""Register the browser_* tools on the shared FastMCP server."""
from __future__ import annotations

from fastmcp.utilities.types import Image
from mcp.types import ToolAnnotations

from .manager import BrowserManager

_READ = ToolAnnotations(readOnlyHint=True, openWorldHint=True)
_ACT = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True)


def register_browser_tools(mcp, mgr: BrowserManager) -> None:
    """Add browser tool functions bound to one BrowserManager to ``mcp``."""

    @mcp.tool(name="browser_navigate",
              description="Open a URL in Chrome (connects to Chrome over CDP; launches Chrome with a private profile if not running).",
              annotations=_ACT)
    async def browser_navigate(url: str, new_tab: bool = False) -> str:
        return await mgr.navigate(url, new_tab)

    @mcp.tool(name="browser_snapshot",
              description="List the interactive elements of the current page with refs (e1, e2 ...). Pass those refs to browser_click / browser_type / browser_fill_form. include_text=true also dumps the visible text.",
              annotations=_READ)
    async def browser_snapshot(include_text: bool = False) -> str:
        return await mgr.snapshot(include_text)

    @mcp.tool(name="browser_click",
              description="Click an element by ref (from browser_snapshot) or CSS selector.",
              annotations=_ACT)
    async def browser_click(ref: str = "", selector: str = "") -> str:
        return await mgr.click(ref, selector)

    @mcp.tool(name="browser_type",
              description="Fill text into an input/textarea identified by ref. submit=true presses Enter after typing.",
              annotations=_ACT)
    async def browser_type(ref: str, text: str, submit: bool = False) -> str:
        return await mgr.type_text(ref, text, submit)

    @mcp.tool(name="browser_fill_form",
              description='Fill several fields at once. fields = [{"ref": "e3", "value": "..."}, ...] (selects are set by option value).',
              annotations=_ACT)
    async def browser_fill_form(fields: list[dict[str, str]]) -> str:
        return await mgr.fill_form(fields)

    @mcp.tool(name="browser_select_option",
              description="Choose option(s) by value on a <select> ref.",
              annotations=_ACT)
    async def browser_select_option(ref: str, values: list[str]) -> str:
        return await mgr.select_option(ref, values)

    @mcp.tool(name="browser_hover", description="Hover an element by ref.", annotations=_ACT)
    async def browser_hover(ref: str) -> str:
        return await mgr.hover(ref)

    @mcp.tool(name="browser_press_key",
              description='Press a keyboard key, e.g. "Enter", "Escape", "PageDown", "Control+A".',
              annotations=_ACT)
    async def browser_press_key(key: str) -> str:
        return await mgr.press_key(key)

    @mcp.tool(name="browser_evaluate",
              description="Evaluate a JavaScript function/expression in the page and return its JSON result (trusted code only).",
              annotations=_ACT)
    async def browser_evaluate(function: str) -> str:
        return await mgr.evaluate(function)

    @mcp.tool(name="browser_take_screenshot",
              description="Take a PNG screenshot of the visible page (full_page=true for the whole scrollable page) or of an element ref. Returned as image content.",
              annotations=_READ)
    async def browser_take_screenshot(full_page: bool = False, ref: str = "") -> Image:
        data = await mgr.screenshot_bytes(full_page=full_page, ref=ref)
        return Image(data=data, format="png")

    @mcp.tool(name="browser_tabs",
              description='Tabs: action="list" | "new" (optional url) | "select" (index) | "close" (index, default active).',
              annotations=_ACT)
    async def browser_tabs(action: str = "list", index: int = -1, url: str = "") -> str:
        return await mgr.tabs(action, index, url)

    @mcp.tool(name="browser_wait_for",
              description="Wait: time_seconds to sleep, text to appear, text_gone to disappear (any combination).",
              annotations=_READ)
    async def browser_wait_for(time_seconds: float = 0, text: str = "", text_gone: str = "") -> str:
        return await mgr.wait_for(time_seconds, text, text_gone)

    @mcp.tool(name="browser_navigate_back", description="Go back in the current tab's history.", annotations=_ACT)
    async def browser_navigate_back() -> str:
        return await mgr.back()

    @mcp.tool(name="browser_console_messages",
              description="Tail the console messages collected for the current tab.",
              annotations=_READ)
    async def browser_console_messages(limit: int = 20) -> str:
        return await mgr.console_messages(limit)

    @mcp.tool(name="browser_close",
              description="Close the current tab.",
              annotations=_ACT)
    async def browser_close() -> str:
        return await mgr.close_page()

    @mcp.tool(name="browser_resize",
              description="Resize the browser window (device-independent pixels), e.g. width=1280 height=800.",
              annotations=_ACT)
    async def browser_resize(width: int, height: int) -> str:
        return await mgr.resize(width, height)

    @mcp.tool(name="browser_handle_dialog",
              description="Accept or dismiss the JavaScript dialog (alert/confirm/prompt) currently blocking the page; other browser tools fail while a dialog is open. prompt_text fills prompt dialogs.",
              annotations=_ACT)
    async def browser_handle_dialog(accept: bool = True, prompt_text: str = "") -> str:
        return await mgr.handle_dialog(accept, prompt_text)

    @mcp.tool(name="browser_emulate_media",
              description='Emulate media: media="screen"|"print"; color_scheme="dark"|"light"|"no-preference"; also reduced_motion, forced_colors, contrast.',
              annotations=_ACT)
    async def browser_emulate_media(media: str = "", color_scheme: str = "", reduced_motion: str = "",
                                    forced_colors: str = "", contrast: str = "") -> str:
        return await mgr.emulate_media(media, color_scheme, reduced_motion, forced_colors, contrast)

    @mcp.tool(name="browser_file_upload",
              description="Upload local file path(s): pass ref of a <input type=file>, or if a click opened a file chooser leave ref empty and give paths.",
              annotations=_ACT)
    async def browser_file_upload(paths: list[str], ref: str = "") -> str:
        return await mgr.file_upload(ref, paths)

    @mcp.tool(name="browser_drag",
              description="Drag the element at from_ref onto the element at to_ref (HTML5 / pointer drag).",
              annotations=_ACT)
    async def browser_drag(from_ref: str, to_ref: str) -> str:
        return await mgr.drag(from_ref, to_ref)

    @mcp.tool(name="browser_drop",
              description="Drop local files onto the element at ref by dispatching dragenter/dragover/drop with a synthetic DataTransfer.",
              annotations=_ACT)
    async def browser_drop(ref: str, paths: list[str]) -> str:
        return await mgr.drop(ref, paths)

    @mcp.tool(name="browser_find",
              description="Search the visible page text for a string; returns the match count and snippets (no refs).",
              annotations=_READ)
    async def browser_find(text: str) -> str:
        return await mgr.find(text)

    @mcp.tool(name="browser_network_requests",
              description="List network requests recorded for the current tab: #index METHOD url → status.",
              annotations=_READ)
    async def browser_network_requests(limit: int = 50) -> str:
        return await mgr.network_requests(limit)

    @mcp.tool(name="browser_network_request",
              description="Details (method, url, status, headers, post data, failure) of a recorded request by index from browser_network_requests.",
              annotations=_READ)
    async def browser_network_request(index: int) -> str:
        return await mgr.network_request(index)

    @mcp.tool(name="browser_run_code_unsafe",
              description="Run trusted Python Playwright code inside the server: the code becomes the body of `async def f(page, context)` (await page.* allowed; `return` a value). Dangerous — trusted callers only.",
              annotations=_ACT)
    async def browser_run_code_unsafe(code: str) -> str:
        return await mgr.run_code_unsafe(code)
