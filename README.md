# windows-pc-mcp

**一个 MCP 服务、一个端口**：同时提供 Windows 桌面操作和 Chrome 浏览器操作，全部 Python，**两套源码都在仓库里，直接改**。

- **桌面 / 原生应用（20 个工具）** —— 源码内置在 `src/windows_mcp/`：fork 自 [CursorTouch/Windows-MCP](https://github.com/CursorTouch/Windows-MCP) 0.8.5（MIT，保留原 LICENSE），不再从 PyPI 装。`Snapshot`（UIA 树）、`Screenshot`、`Click`、`Type`、`App`、`PowerShell`、`Registry`、`Clipboard`、`Process`…
- **Chrome 浏览器（25 个 `browser_*` 工具）** —— `src/windows_pc_mcp/browser/`：按 Playwright MCP 的工具面用 Playwright（async）+ CDP 重写，`navigate / snapshot / click / type / fill_form / evaluate / take_screenshot / network_requests / handle_dialog / file_upload / drag / run_code_unsafe …`
- **一个进程**：FastMCP（streamable-http）挂 `http://<host>:<port>/mcp`；Bearer 令牌 + IP 白名单直接用 `src/windows_mcp/infrastructure/security.py` 里的中间件

```
MCP client ── HTTP /mcp (Bearer) ──► windows-pc-mcp (FastMCP, :8931)
                                      ├─ desktop tools  (src/windows_mcp)  ── UIA COM / Win32 ──► 桌面、原生应用
                                      └─ browser tools  (src/windows_pc_mcp/browser) ── CDP 127.0.0.1:9222 ─► Chrome
```

> 架构图：`docs/architecture.svg`（渲染版 `docs/architecture.png`）
> 历史：本仓库先是「两套独立服务（8931 Node + 8933 Python）+ 上游源码快照」，后改为 pip 依赖的薄封装，现版本（0.2.0）把桌面源码并回 `src/windows_mcp/` 并把浏览器工具补到 25 个 —— 以源码为基础继续开发。

## 目录

```
src/
  windows_mcp/           桌面 20 工具源码（fork 自 Windows-MCP 0.8.5，MIT；见该目录 LICENSE）
    __main__.py          _build_mcp()：FastMCP 工厂 + lifespan + HTTP 中间件（auth_key / ip_allowlist）
    tools/               App, Snapshot, Screenshot, Click, Type, Scroll, Scrape, PowerShell, Registry…
    desktop/ tree/ uia/  窗口/截图/UIA 树；powershell/ process/ registry/ vdm/ watchdog/ filesystem/ …
  windows_pc_mcp/        统一服务的胶水层
    __main__.py          click CLI：serve [--host --port --auth-key --ip-allowlist --cdp-url …]
    server.py            build_mcp()：windows_mcp._build_mcp() + register_browser_tools()
    browser/manager.py   BrowserManager：CDP 连接/自动拉起 Chrome、标签页、ref 快照、网络/对话框/文件选择器记录
    browser/tools.py     25 个 browser_* MCP 工具
scripts/install.ps1      uv tool 安装 + 计划任务 + 防火墙
scripts/start.ps1        确保 Chrome(CDP) → 启动 windows-pc-mcp（计划任务 / 手动共用）
skill/SKILL.md           给 Agent 的技能说明（工具选择、参数、坑）
docs/                    架构图 svg/png
pyproject.toml           依赖 = windows_mcp 原有依赖 + playwright（不再依赖 pip 的 windows-mcp）
```

## 安装（Windows，管理员 PowerShell）

前置：Python 3.12+、[uv](https://docs.astral.sh/uv/)（脚本缺了会用 pip 装）、**系统已装的 Chrome**（直接用它，不另装、也不下载 Playwright 自带浏览器；找不到时 `--chrome-path` 指定）、Tailscale。

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

脚本做三件事：
1. `uv tool install --force <本目录>` → 得到 `windows-pc-mcp.exe`（在 `%USERPROFILE%\.local\bin`）
2. 建计划任务 `MinisWindowsPC`（登录时自启、`/it` 交互桌面会话）
3. 防火墙只放行 `100.64.0.0/10` 到 TCP 8931

手动启动 / 重启：
```powershell
schtasks /run /tn MinisWindowsPC
# 或直接： powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1
```

`start.ps1` 的默认值：`-BindHost 100.64.0.4 -Port 8931 -CdpPort 9222`，Chrome profile 在 `%LOCALAPPDATA%\windows-pc-mcp\chrome-profile`，数据目录 `%USERPROFILE%\windows-pc`（`key.txt` 首次自动生成、`server.log`）。

## 接入 MCP 客户端

- URL：`http://<host>:8931/mcp`
- Header：`Authorization: Bearer <key>`；key 在 `%USERPROFILE%\windows-pc\key.txt`
- 无令牌 → 401；不在 `--ip-allowlist` 里 → 403

Minis 例子：
```sh
minis-config add mcp '{"id":"windows-pc","url":"http://100.64.0.4:8931/mcp","headers":{"Authorization":"Bearer <key.txt 里的值>"}}'
```

自检：
```powershell
curl.exe -sS -o NUL -w "%{http_code}\n" http://100.64.0.4:8931/mcp   # 401（无令牌）是对的
```

## 工具清单（共 45 个）

桌面（`src/windows_mcp/tools/`，名字不变）：
`App, DisplayInventory, FileSystem, PowerShell, Snapshot, Screenshot, Click, Type, Scroll, Move, Shortcut, Wait, WaitFor, Scrape, MultiSelect, MultiEdit, Clipboard, Process, Notification, Registry`

浏览器（`src/windows_pc_mcp/browser/tools.py`，25 个）：

| 工具 | 作用 |
|:--|:--|
| `browser_navigate` | 打开 URL（`new_tab` 可选） |
| `browser_navigate_back` | 后退 |
| `browser_snapshot` | 列出当前页可交互元素 + `ref`（e1..），`include_text` 附正文 |
| `browser_click` | 按 `ref` 或 `selector` 点击 |
| `browser_type` | 按 `ref` 填入文本（`submit` 回车提交） |
| `browser_fill_form` | 批量填 `[{ref,value}]`（select 自动走 select_option） |
| `browser_select_option` / `browser_hover` / `browser_press_key` / `browser_drag` | 选下拉 / 悬停 / 按键 / 拖拽（from_ref→to_ref） |
| `browser_evaluate` | 在页面执行 JS 并返回结果 |
| `browser_find` | 在页面可见文本里找字符串（计数+片段） |
| `browser_take_screenshot` | PNG 截图（整页或某 ref，图片内容返回） |
| `browser_tabs` | `list / new / select / close` + `index/url` |
| `browser_close` | 关闭当前标签页 |
| `browser_resize` | 调整浏览器窗口大小（CDP `Browser.setWindowBounds`，失败回退 viewport） |
| `browser_wait_for` | 等时间 / 等文本出现 / 等文本消失 |
| `browser_console_messages` | 最近的控制台消息（每页保留 200 条） |
| `browser_network_requests` / `browser_network_request` | 当前页网络请求列表（`#index METHOD url → status`）/ 按 index 看详情（headers、post data、failure） |
| `browser_handle_dialog` | 接受/关闭 JS 对话框（`accept`、`prompt_text`） |
| `browser_emulate_media` | `media`、`color_scheme`、`reduced_motion`、`forced_colors`、`contrast` |
| `browser_file_upload` | 上传本地文件：给 `ref`（`<input type=file>`）或对已触发的 file chooser 传 `paths` |
| `browser_drop` | 把本地文件以合成 DataTransfer 拖放到 `ref` 元素（dragenter/dragover/drop） |
| `browser_run_code_unsafe` | 执行受信任的 Python Playwright 代码（作为 `async def f(page, context)` 的函数体，可 `return` 值） |

要点：
- `browser_snapshot` 会把 `data-winpc-ref` 写到元素上，页面刷新后 ref 失效 —— 操作前先 `browser_snapshot`。
- **JS 对话框（alert/confirm/prompt）现在会挂起页面**：其他浏览器工具会报 “a JS dialog is open …”，调 `browser_handle_dialog(accept=true|false, prompt_text=…)` 解决。（旧版是自动 dismiss）
- 网络记录是按标签页的 `page.on("request"/"response"/"requestfailed")` 环形缓存（每页 200 条），不抓 response body。

## 安全

- 只绑 tailnet 地址 + 防火墙只放行 `100.64.0.0/10`；Bearer 必开（`--auth-key`），不要绑 `0.0.0.0` 到公网。
- `browser_evaluate` / `browser_run_code_unsafe` / `PowerShell` 是真执行代码；给谁开放要心里有数（`run_code_unsafe` 跑在服务进程里，等价于本机 Python）。
- Chrome 的 CDP 9222 仅绑 `127.0.0.1`；Chrome 136+ 要求配独立 `--user-data-dir`（`start.ps1` 已用独立 profile）。
- 服务和 Chrome 必须跑在「登录的桌面会话」（计划任务 `/it`）；ssh 的 session 0 看不到桌面。

## 许可

- 本包：MIT（见 `LICENSE`）
- `src/windows_mcp/`：MIT，Copyright (c) 2025 JEOMON GEORGE（原 `src/windows_mcp/LICENSE` 保留）
- 浏览器部分依赖 [Playwright](https://github.com/microsoft/playwright)（Apache-2.0）
