"""CLI entry point: windows-pc-mcp serve [...]"""
from __future__ import annotations

from pathlib import Path

import click


@click.group()
def cli() -> None:
    """windows-pc-mcp — one MCP server for a Windows PC (desktop + Chrome)."""


@cli.command()
@click.option("--host", default="100.64.0.4", show_default=True, help="监听地址（tailnet IP）。")
@click.option("--port", default=8931, show_default=True, type=int, help="MCP 端口。")
@click.option(
    "--transport",
    default="streamable-http",
    show_default=True,
    type=click.Choice(["streamable-http", "sse", "stdio"]),
)
@click.option("--auth-key", default=None, envvar="WINPC_AUTH_KEY", help="Bearer 令牌（HTTP 传输用；留空=不鉴权）。")
@click.option("--auth-key-file", default=None, type=click.Path(), help="从文件读 Bearer 令牌（自动去空白）。")
@click.option("--ip-allowlist", default="100.64.0.0/10", show_default=True, help="逗号分隔的 CIDR 白名单；留空=不限制。")
@click.option("--cdp-url", default="http://127.0.0.1:9222", show_default=True, help="Chrome DevTools (CDP) 端点。")
@click.option("--chrome-path", default=None, envvar="WINPC_CHROME_PATH", help="chrome.exe；空=自动探测。")
@click.option("--chrome-profile", default=None, help="Chrome 用户数据目录（需要时由服务自动拉起 Chrome）。")
@click.option("--no-auto-launch", is_flag=True, help="不自动拉起 Chrome，只连接已在跑的 CDP 端口。")
def serve(
    host: str,
    port: int,
    transport: str,
    auth_key: str | None,
    auth_key_file: str | None,
    ip_allowlist: str,
    cdp_url: str,
    chrome_path: str | None,
    chrome_profile: str | None,
    no_auto_launch: bool,
) -> None:
    """启动统一 MCP 服务：桌面工具(20) + 浏览器工具(14)。"""
    key = auth_key
    if auth_key_file:
        key = Path(auth_key_file).read_text(encoding="utf-8").strip()

    from .server import build_mcp

    mcp = build_mcp(
        cdp_url=cdp_url,
        chrome_path=chrome_path,
        chrome_profile=chrome_profile,
        auto_launch=not no_auto_launch,
    )

    if transport == "stdio":
        mcp.run(transport="stdio", show_banner=False)
        return

    from windows_mcp.__main__ import _http_middleware
    from windows_mcp.infrastructure.security import parse_ip_allowlist

    raw_allow = [x.strip() for x in ip_allowlist.split(",") if x.strip()]
    allow = parse_ip_allowlist(raw_allow)  # middleware expects ip_network objects
    middleware = _http_middleware(auth_key=key, ip_allowlist=allow)
    click.echo(
        f"windows-pc-mcp: transport={transport} http://{host}:{port}/mcp "
        f"auth={'on' if key else 'OFF'} ip_allowlist={raw_allow or 'any'} cdp={cdp_url}"
    )
    mcp.run(
        transport=transport,
        host=host,
        port=port,
        show_banner=False,
        middleware=middleware,
    )


def main() -> None:
    cli()


if __name__ == "__main__":
    cli()
