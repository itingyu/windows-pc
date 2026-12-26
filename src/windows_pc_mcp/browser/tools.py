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
