"""tools subpackage — registers all MCP tool definitions on a FastMCP instance."""

from windows_pc_mcp.desktop_core.tools import (
    app,
    clipboard,
    display,
    filesystem,
    input,
    multi,
    notification,
    process,
    registry,
    scrape,
    shell,
    snapshot,
)
from windows_pc_mcp.desktop_core.browser.tools import register_browser_tools

_MODULES = [
    app,
    display,
    shell,
    filesystem,
    snapshot,
    input,
    scrape,
    multi,
    clipboard,
    process,
    notification,
    registry,
]


def register_all(mcp, *, get_desktop=None, get_analytics=None, get_browser=None):
    """Register every tool module on *mcp* — desktop (20) and browser (26).

    *get_desktop*, *get_analytics* and *get_browser* are zero-arg callables that
    return the current ``Desktop`` / ``PostHogAnalytics`` / ``BrowserContext``
    instances (resolved lazily so tools can be registered before ``lifespan``
    initializes the singletons). Pass ``None`` for a group to skip it (``--tools``).
    """
    if get_desktop is not None:
        for mod in _MODULES:
            mod.register(mcp, get_desktop=get_desktop, get_analytics=get_analytics)
    if get_browser is not None:
        register_browser_tools(mcp, get_context=get_browser)
