# windows-pc

Windows 桌面 + 浏览器「双 MCP」：一个仓库收齐两套 MCP 服务、安装脚本和技能文档。任何支持 Streamable HTTP 的 MCP 客户端都能通过 tailnet 同时拿到这两种能力。

| 服务 | 端口 | 工具数 | 运行时 | 管什么 |
|:--|:--|:--|:--|:--|
| Playwright MCP | 8931 | 25 | Node.js · `@playwright/mcp` | Chrome：navigate / click / type / snapshot / screenshot / network / tabs … |
| Windows-MCP | 8933 | 20 | Python · `windows-mcp`（FastMCP） | 桌面与原生应用：UIA 树 / 截图 / 键鼠 / 窗口 / 剪贴板 / PowerShell / 注册表 … |

![architecture](docs/architecture.png)

## 目录

- `servers/windows-mcp/` —— 上游 [CursorTouch/Windows-MCP](https://github.com/CursorTouch/Windows-MCP) 源码快照（MIT）
- `servers/playwright-mcp/` —— 上游 [microsoft/playwright-mcp](https://github.com/microsoft/playwright-mcp) 入口包（Apache-2.0）；真正实现在 [microsoft/playwright](https://github.com/microsoft/playwright) 的 `packages/playwright-core/src/tools/{mcp,backend,utils/mcp}`
- `scripts/install.ps1` —— 一键安装（npm / uv / 计划任务 / 防火墙）
- `scripts/start-playwright-mcp.ps1`、`scripts/start-windows-mcp.ps1` —— 常驻启动脚本（计划任务调用）
- `skill/SKILL.md` —— 给 Agent 用的技能说明（何时用哪个、参数、坑）
- `docs/` —— 架构图（SVG / PNG）与源码笔记

## 快速开始（Windows）

前置：Node.js 20+、Python 3.10+、Tailscale（或任何客户端可达的网段），用**管理员** PowerShell：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

脚本会：
1. `npm i -g @playwright/mcp`
2. `pip install uv` → `uv tool install windows-mcp`
3. 建两个计划任务（登录时在**交互桌面会话**启动，默认绑 tailnet 地址 `100.64.0.4`）
4. 防火墙只放行 `100.64.0.0/10` 到 8931 / 8933

手动启动 / 重启：

```powershell
schtasks /run /tn MinisPlaywrightMCP
schtasks /run /tn MinisWindowsMCP
```

## 接入 MCP 客户端

- Playwright MCP：`http://<bind-host>:8931/mcp`（无鉴权，靠绑定地址 + 防火墙）
- Windows-MCP：`http://<bind-host>:8933/mcp`，需请求头 `Authorization: Bearer <key>`；key 首次启动自动生成在 `%USERPROFILE%\windows-mcp\key.txt`

Minis 示例：

```sh
minis-config add mcp '{"id":"playwright-win","url":"http://100.64.0.4:8931/mcp"}'
minis-config add mcp '{"id":"windows-mcp","url":"http://100.64.0.4:8933/mcp","headers":{"Authorization":"Bearer <key.txt 里的令牌>"}}'
```

自检：

```powershell
curl.exe -sS -o NUL -w "%{http_code}\n" http://100.64.0.4:8933/mcp   # 无令牌返回 401 是对的
```

## 安全提醒

- 默认只绑 tailnet 地址，防火墙只放 `100.64.0.0/10`；不要把 0.0.0.0 暴露到公网。
- Windows-MCP 是「能点你桌面」的能力：`--auth-key` 必开，必要时加 `--control-policy strict` 收紧。
- Chrome CDP 端口只绑 `127.0.0.1`；`--remote-debugging-port` 必须配独立的 `--user-data-dir`（Chrome 136+ 的硬性要求）。
- 两个服务都要跑在**登录的桌面会话**里（计划任务 `/it`）；ssh 的 session 0 看不到桌面。

## License

- `servers/windows-mcp/`：MIT（原 `LICENSE.md` 保留）
- `servers/playwright-mcp/`：Apache-2.0（原 `LICENSE` 保留）
- 其余 `scripts/`、`docs/`、`skill/`：MIT（见根目录 `LICENSE`）
