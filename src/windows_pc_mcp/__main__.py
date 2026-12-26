"""CLI for windows-pc-mcp: ``windows-pc-mcp serve [options]``."""
from __future__ import annotations

from pathlib import Path

import click

from .config import Settings


@click.group()
def cli() -> None:
    """windows-pc-mcp — one MCP server for a Windows desktop + Chrome (all Python)."""


@cli.command()
@click.option("--host", default="127.0.0.1", show_default=True, help="Bind address (HTTP transports); use 0.0.0.0 or a LAN IP to serve other devices.")
@click.option("--port", default=47831, show_default=True, type=int, help="Bind port (HTTP transports).")
@click.option("--transport", default="streamable-http", show_default=True,
              type=click.Choice(["streamable-http", "sse", "stdio"]))
@click.option("--auth-key", default=None, envvar="WINPC_AUTH_KEY", help="Bearer token required on HTTP.")
@click.option("--auth-key-file", default=None, type=click.Path(), help="Read the bearer token from this file.")
@click.option("--no-auth", is_flag=True, help="Disable HTTP authentication (no bearer token). Use only on loopback or a trusted/firewalled network.")
@click.option("--ip-allowlist", default="", show_default=True,
              help="Comma separated CIDRs allowed to connect (empty = no IP filter; all connections still need the Bearer token).")
@click.option("--cdp-url", default="http://127.0.0.1:47822", show_default=True,
              help="Chrome DevTools endpoint (browser tools attach here).")
@click.option("--chrome-path", default=None, envvar="WINPC_CHROME_PATH",
              help="chrome.exe used when the browser has to be launched (auto-detected when empty).")
@click.option("--chrome-profile", default=None,
              help="Chrome --user-data-dir for the dedicated profile (default: %%LOCALAPPDATA%%\\windows-pc-mcp\\chrome-profile).")
@click.option("--no-auto-launch", is_flag=True, help="Never launch Chrome; only attach to a running one.")
@click.option("--tools", default="all", show_default=True, type=click.Choice(["all", "browser", "desktop"]),
              help="Tool group to expose: all (45), browser only (26), or desktop only (20).")
@click.option("--exclude-tools", default="", show_default=True,
              help="Comma separated tool names to leave out (e.g. Registry,Notification).")
@click.option("--brief-tools", is_flag=True, help="Shorten tool descriptions to one sentence (fewer tokens per turn).")
def serve(host: str, port: int, transport: str, auth_key: str | None, auth_key_file: str | None,
          no_auth: bool, ip_allowlist: str, cdp_url: str, chrome_path: str | None, chrome_profile: str | None,
          no_auto_launch: bool, tools: str, exclude_tools: str, brief_tools: bool) -> None:
    """Run the unified windows-pc MCP server: 20 desktop tools + 25 browser_* tools."""
    if no_auth:
        auth_key = None
    elif auth_key_file:
        auth_key = Path(auth_key_file).read_text(encoding="utf-8").strip()
    allow = tuple(x.strip() for x in ip_allowlist.split(",") if x.strip())
    exclude = tuple(x.strip() for x in exclude_tools.split(",") if x.strip())
    settings = Settings(host=host, port=port, auth_key=auth_key, ip_allowlist=allow,
                        cdp_url=cdp_url, chrome_path=chrome_path,
                        chrome_profile=chrome_profile, auto_launch=not no_auto_launch,
                        tools=tools, exclude_tools=exclude, brief_tools=brief_tools)

    from .server import create_app

    mcp = create_app(settings)
    if transport == "stdio":
        mcp.run(transport="stdio", show_banner=False)
        return

    from .security import build_middleware

    middleware = build_middleware(auth_key=auth_key, ip_allowlist=allow)
    click.echo(
        f"windows-pc-mcp: one server, transport={transport} http://{host}:{port}/mcp "
        f"auth={'on' if auth_key else 'OFF'} ip_allowlist={list(allow) or 'any'} cdp={cdp_url} "
        f"tools={tools}{'-' + ','.join(exclude) if exclude else ''}{' brief' if brief_tools else ''}"
    )
    if not auth_key and host not in ("127.0.0.1", "localhost", "::1"):
        click.echo("WARN: auth is OFF and the server is bound beyond loopback; anyone who can reach this port gets full desktop/browser control", err=True)
    mcp.run(transport=transport, host=host, port=port, show_banner=False, middleware=middleware)


if __name__ == "__main__":
    cli()
