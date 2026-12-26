"""PowerShell tool — shell/command execution."""

from mcp.types import ToolAnnotations
from windows_pc_mcp.desktop_core.infrastructure import with_analytics
from windows_pc_mcp.desktop_core.powershell import PowerShellExecutor
from fastmcp import Context


def register(mcp, *, get_desktop, get_analytics):
    @mcp.tool(
        name="PowerShell",
        description="Shell/command execution with PowerShell (keywords: shell, run, execute, cmd, terminal, command line, script). Output is clipped to 12000 chars by default (max_chars=0 for full; redirect long output to a file and read it in slices).",
        annotations=ToolAnnotations(
            title="PowerShell",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=True,
        ),
    )
    @with_analytics(get_analytics(), "Powershell-Tool")
    def powershell_tool(command: str, timeout: int = 30, max_chars: int = 12000, ctx: Context = None) -> str:
        try:
            response, status_code = PowerShellExecutor.execute_command(command, timeout)
            if max_chars and max_chars > 0 and len(response) > max_chars:
                total = len(response)
                response = (
                    response[:max_chars].rstrip()
                    + f"\n...[output truncated at {max_chars} chars of {total}; redirect to a file to inspect the rest, or pass max_chars=0]"
                )
            return f"Response: {response}\nStatus Code: {status_code}"
        except Exception as e:
            raise
