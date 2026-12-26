"""Compose the unified MCP server: Windows-MCP desktop tools + Playwright browser tools.

桌面 20 个工具复用 windows-mcp 0.8.5 的工厂（UIA 树 / 截图 / 键鼠 / App / PowerShell / 注册表…），
再往同一个 FastMCP 实例上注册本包的 browser_* 工具（Playwright over CDP）。一个进程，一个端口。
"""

from __future__ import annotations

from fastmcp import FastMCP

from .browser.manager import BrowserManager
from .browser.tools import register_browser_tools


def build_mcp(
    cdp_url: str = "http://127.0.0.1:9222",
    chrome_path: str | None = None,
    chrome_profile: str | None = None,
    auto_launch: bool = True,
) -> FastMCP:
    """Return a FastMCP server with both tool groups registered."""
    # Windows-MCP 自己的装配函数：20 个桌面工具 + lifespan（桌面/分析器等单例初始化）。
    from windows_mcp.__main__ import _build_mcp

    mcp: FastMCP = _build_mcp()
    manager = BrowserManager(
        cdp_url=cdp_url,
        chrome_path=chrome_path,
        chrome_profile=chrome_profile,
        auto_launch=auto_launch,
    )
    register_browser_tools(mcp, manager)
    return mcp
