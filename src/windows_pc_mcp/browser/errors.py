"""Browser errors surfaced as MCP tool errors."""


class BrowserError(RuntimeError):
    """A user-facing browser/tool error (invalid target, blocked by modal, no Chrome...)."""
