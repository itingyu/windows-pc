"""Unified settings for the windows-pc-mcp server (desktop + browser)."""
from __future__ import annotations

from dataclasses import dataclass

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 47831
DEFAULT_CDP_URL = "http://127.0.0.1:47822"
DEFAULT_IP_ALLOWLIST: tuple[str, ...] = ()


@dataclass
class Settings:
    """Everything the unified server needs, shared by the desktop and browser sides."""

    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    auth_key: str | None = None
    ip_allowlist: tuple[str, ...] = DEFAULT_IP_ALLOWLIST
    # --- browser (Chrome over CDP) ---
    cdp_url: str = DEFAULT_CDP_URL
    chrome_path: str | None = None
    chrome_profile: str | None = None
    auto_launch: bool = True
    # --- tool surface ---
    tools: str = "all"                        # all | browser | desktop
    exclude_tools: tuple[str, ...] = ()       # tool names to leave out
    brief_tools: bool = False                 # shorten tool descriptions to one sentence
