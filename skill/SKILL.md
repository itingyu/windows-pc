---
name: windows-pc
description: "操控 Windows 台式机（desktop-cr0ou09 / 100.64.0.4）的桌面、原生应用和 Chrome 浏览器。桌面/应用：读界面树、点控件、键鼠、开关应用、截屏、剪贴板、进程、PowerShell、注册表（Windows-MCP 服务 windows-mcp）；浏览器：打开网页、点击、填表、截图、控制台/网络（Playwright MCP 服务 playwright-win）。触发词：Windows 桌面、操作电脑桌面、电脑上点一下、电脑键鼠、打开电脑上的应用、电脑截屏、看电脑屏幕、windows-mcp、Snapshot、Click、Windows 浏览器、电脑浏览器、在电脑上打开网页、chrome 操作、playwright-win、浏览器截图。"
version: 1.2.0
---

# Windows 台式机操控：桌面/应用 + Chrome 浏览器

两个 MCP 都跑在 Windows 的登录桌面会话（session 1），仓库见 `windows-pc`。**先选对工具**：管整个桌面、原生应用、键鼠、进程 > `windows-mcp`；只管 Chrome 里的网页 > `playwright-win`。

## 服务一览

| 服务 | 地址 | 用途 | 目录 / 任务 |
|:--|:--|:--|:--|
| `windows-mcp` | `http://<host>:8933/mcp`（Bearer 令牌，IP 白名单 100.64.0.0/10） | 桌面 + 原生应用（20 工具） | `%USERPROFILE%\windows-mcp\`，任务 `MinisWindowsMCP` |
| `playwright-win` | `http://<host>:8931/mcp` | Chrome 网页自动化（Playwright） | `%USERPROFILE%\playwright-mcp\`，任务 `MinisPlaywrightMCP` |
| Chrome（CDP 127.0.0.1:9222） | 独立 profile `playwright-mcp\profile` | 给 Playwright 用 | 由 `start-playwright-mcp.ps1` 启动 |

命令：`minis-mcp-cli tools windows-mcp`、`minis-mcp-cli call windows-mcp Snapshot '{}'`；`minis-mcp-cli call playwright-win browser_navigate '{"url":"..."}'`。

## A. 桌面与应用（windows-mcp）

20 个工具：`App`（launch/switch/resize）、`DisplayInventory`、`Snapshot`（UIA 界面树文本）、`Screenshot`、`Click`、`Type`、`Scroll`、`Move`、`Shortcut`、`Wait`、`WaitFor`、`Scrape`、`MultiSelect`、`MultiEdit`、`Clipboard`、`Process`、`PowerShell`、`Registry`、`Notification`、`FileSystem`。

- **定位优先用 `Snapshot`**（纯文本 UIA 树，按 name/role 找控件再 `Click`）；`Screenshot` 会把图塞进上下文（默认上限 1920×1080），只在必须看画面时用，可传 `region`/`display` 缩小。
- `Snapshot` 太大时传 `region`、`display`、`max_tree_elements`。
- 输入类工具（Click/Type/Scroll/Move/Shortcut/MultiSelect/MultiEdit、App 的 switch/resize）在版本放开控制权闸门后受其管辖（默认 relaxed、空闲 10s）；PowerShell/launch/kill/Clipboard 写按更严策略。
- 坐标是物理像素（本机 2560×1600，DPI 144，缩放 1.5）；多显示器用 `DisplayInventory`。
- Chrome 窗口的 UIA 树很碎（中文按字拆），浏览器别用 Snapshot，改用 `playwright-win`。
- UIA 遍历卡死某应用时，用环境变量 `WINDOWS_MCP_EXCLUDE_PROCESSES` 排除它再重启任务。
- 首次启动/首次调用慢几秒（加载 UIA）。无令牌访问 401；令牌在 `%USERPROFILE%\windows-mcp\key.txt`，客户端 header 为 `Authorization: Bearer <key>`。
- 可执行：`%USERPROFILE%\.local\bin\windows-mcp.exe`（`uv tool install windows-mcp` 0.8.5）。

## B. 浏览器（playwright-win）

- Playwright MCP 通过 `--cdp-endpoint http://127.0.0.1:9222` 连接 `start-playwright-mcp.ps1` 启动的 Chrome（独立 profile，网站登录态在这个 profile 里）。
- `--allowed-hosts` 必须写「host:port」（如 `100.64.0.4:8931`），否则 Host 校验 403。Chrome 的 CDP 端口只绑 127.0.0.1。
- 手动关掉该 Chrome 窗口后 MCP 也断，要整任务重启（脚本会先清旧 Chrome/node 再起全套）。

## 管理

```powershell
schtasks /end /tn MinisWindowsMCP;      schtasks /run /tn MinisWindowsMCP
schtasks /end /tn MinisPlaywrightMCP;   schtasks /run /tn MinisPlaywrightMCP
Get-Content $env:USERPROFILE\windows-mcp\server.log -Tail 15
Get-Content $env:USERPROFILE\playwright-mcp\server.log -Tail 20
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -in 9222,8931,8933 }
```

从别的机器运维时经 ssh（`aliyun1-ops` 的 `ssh-hosts.sh run win '…'`）。

## 坑

- 两个服务都必须跑在用户交互会话（`/it` 计划任务，登录自启）；SSH 的 session 0 看不到桌面。
- 防火墙只放行 100.64.0.0/10 的 8931、8933。
