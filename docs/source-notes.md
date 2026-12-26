# 两个 Windows MCP：源码笔记

架构图见同目录 [architecture.svg](architecture.svg)（渲染版 architecture.png）。

## 1. Playwright MCP（Node.js，端口 8931）

- 分发仓库 `microsoft/playwright-mcp` 只是薄壳：`cli.js`、`index.js`、`config.d.ts`、README、tests。实现都在 `microsoft/playwright` 的 monorepo 里：
  - `packages/playwright-core/src/tools/mcp/`：`program.ts`（commander 参数）、`config.ts` / `config.d.ts`（能力开关 `--caps`、工具过滤）、`browserFactory.ts`（`launchPersistentContext` 或 `connectOverCDP`，idle watchdog）、`watchdog.ts`、`extensionContextFactory.ts`
  - `packages/playwright-core/src/tools/utils/mcp/`：`server.ts`（`createServer` → `@modelcontextprotocol/sdk` 的 `McpServer`，按 ServerBackend 适配）、`http.ts`（`startMcpHttpServer`：`StreamableHTTPServerTransport` 挂 `/mcp`、`SSEServerTransport` 挂 `/sse`，Host 头校验 `allowedHosts`，会话 Map）
  - `packages/playwright-core/src/tools/backend/`：`tools.ts`（`browserTools` 列表 + `filteredTools(config)`）、browser backend（tab / context 管理）以及 snapshot / response / route / network / keyboard / mouse 等工具实现，共 25 个工具
- 进程模型：`node cli.js --port 8931 --host 100.64.0.4 --allowed-hosts 100.64.0.4:8931 --cdp-endpoint http://127.0.0.1:9222`
- 每个 HTTP 会话 → 一个 ServerBackend（BrowserBackend）→ Playwright `chromium.connectOverCDP` → Browser → BrowserContext → Page
- 本机版本：`@playwright/mcp` 0.0.88，`playwright-core` 1.67.0-alpha-2026-12-17

## 2. Windows-MCP（Python，端口 8933）

- 仓库 `CursorTouch/Windows-MCP`，pip 包 `windows-mcp`（本机 0.8.5，uv tool 装在用户目录）
- `src/windows_mcp/__main__.py`：click CLI（`serve` 子命令）→ `_build_mcp()`（FastMCP + lifespan）→ uvicorn；中间件 `AuthKeyMiddleware`（Bearer）、`IPAllowlistMiddleware`（100.64.0.0/10）、CORS / TrustedHost
- 传输：streamable-http（`/mcp`），另支持 stdio / sse；参数 `--host --port --ip-allowlist --auth-key --transport`
- `tools/`：20 个工具模块（App、DisplayInventory、Snapshot、Screenshot、Click、Type、Scroll、Move、Shortcut、Wait、WaitFor、Scrape、MultiSelect、MultiEdit、Clipboard、Process、PowerShell、Registry、Notification、FileSystem）
- 服务层：`desktop/`（control policy + ledger 控制闸门、截图 dxcam/Pillow、窗口列表）、`tree/` + `uia/`（comtypes IUIAutomation 树遍历、word_runs、预算/缓存/宿主进程）、`powershell/`（长任务作业）、`process/`（psutil）、`registry/`（winreg）、`vdm/`（虚拟桌面）、`watchdog/`（事件）、`notifications/`、`filesystem/`

## 3. 本机部署形态

- 计划任务 `MinisPlaywrightMCP`、`MinisWindowsMCP`：`/it` 交互会话（session 1）、登录自启；日志各自目录 `server.log`
- 防火墙：入站 TCP 8931、8933 仅 100.64.0.0/10；Chrome CDP 9222 只绑 127.0.0.1
- Minis 侧：`/var/minis/mcp-servers/servers.json` 里 `playwright-win`、`windows-mcp` 两个 Streamable HTTP 条目（windows-mcp 带 Bearer，读回为 `***`）
