# windows-pc-mcp

**一个 MCP 服务、一个端口**，同时提供 Windows 桌面操作和 Chrome 浏览器操作，全部用 Python 写。

- **桌面 / 原生应用（20 个工具）**：直接复用 [Windows-MCP](https://github.com/CursorTouch/Windows-MCP) 0.8.5 的 FastMCP 工厂（`windows_mcp.__main__._build_mcp()`）——`Snapshot`（UIA 树）、`Screenshot`、`Click`、`Type`、`App`、`PowerShell`、`Registry`、`Clipboard`、`Process`…
- **Chrome 浏览器（14 个 `browser_*` 工具）**：本包用 Playwright（async）通过 CDP 连本机 Chrome，自己实现 `browser_navigate / snapshot / click / type / fill_form / select_option / hover / press_key / evaluate / take_screenshot / tabs / wait_for / navigate_back / console_messages`
- **一个进程**：FastMCP（streamable-http）挂 `http://<host>:<port>/mcp`；复用 Windows-MCP 的 Bearer 令牌 + IP 白名单中间件

```
MCP client ── HTTP /mcp (Bearer) ──► windows-pc-mcp (FastMCP, :8931)
                                      ├─ desktop tools  (windows_mcp) ── UIA COM / Win32 ──► 桌面、原生应用
                                      └─ browser tools  (playwright)  ── CDP 127.0.0.1:9222 ─► Chrome
```

> 架构图：`docs/architecture.svg`（渲染版 `docs/architecture.png`）

> 本仓库此前是「两套独立服务（8931 Node + 8933 Python）+ 上游源码快照」，已重构为上面这一个 Python 包；旧结构见 git 历史。

## 目录

```
src/windows_pc_mcp/
  __main__.py           click CLI：serve [--host --port --auth-key --ip-allowlist --cdp-url …]
  server.py             build_mcp()：windows_mcp._build_mcp() + 注册 browser_* 工具
  browser/manager.py    BrowserManager：CDP 连接 / 自动拉起 Chrome / 标签页 / 元素 ref 快照 / 操作
  browser/tools.py      14 个 browser_* MCP 工具
scripts/install.ps1     uv tool 安装 + 计划任务 + 防火墙
scripts/start.ps1       确保 Chrome(CDP) → 启动 windows-pc-mcp（计划任务 / 手动共用）
skill/SKILL.md          给 Agent 的技能说明（工具选择、参数、坑）
pyproject.toml          依赖：windows-mcp==0.8.5、playwright、click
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

## 工具清单（共 34 个）

桌面（windows-mcp 提供，名字不变）：
`App, DisplayInventory, FileSystem, PowerShell, Snapshot, Screenshot, Click, Type, Scroll, Move, Shortcut, Wait, WaitFor, Scrape, MultiSelect, MultiEdit, Clipboard, Process, Notification, Registry`

浏览器（本包 `browser_*`）：

| 工具 | 作用 |
|:--|:--|
| `browser_navigate` | 打开 URL（`new_tab` 可选） |
| `browser_snapshot` | 列出当前页可交互元素 + `ref`（e1..），`include_text` 附正文 |
| `browser_click` | 按 `ref` 或 `selector` 点击 |
| `browser_type` | 按 `ref` 填入文本（`submit` 回车提交） |
| `browser_fill_form` | 批量填 `[{ref,value}]`（select 走 select_option） |
| `browser_select_option` / `browser_hover` / `browser_press_key` | 选下拉 / 悬停 / 按键 |
| `browser_evaluate` | 在页面执行 JS 并返回结果 |
| `browser_take_screenshot` | PNG 截图（整页或某 ref；以图片内容返回） |
| `browser_tabs` | `list / new / select / close` + `index/url` |
| `browser_wait_for` | 等时间 / 等文本出现 / 等文本消失 |
| `browser_navigate_back` | 后退 |
| `browser_console_messages` | 最近的控制台消息 |

要点：`browser_snapshot` 会把 `data-winpc-ref` 写到元素上，页面刷新后 ref 失效——操作前先 `browser_snapshot`；弹出的 `alert/confirm` 会**自动 dismiss** 并记在快照末尾。

## 安全

- 只绑 tailnet 地址 + 防火墙只放行 `100.64.0.0/10`；Bearer 必开（`--auth-key`），不要绑 `0.0.0.0` 到公网。
- `browser_evaluate` / `PowerShell` 是真执行代码；给谁开放要心里有数。
- Chrome 的 CDP 9222 仅绑 `127.0.0.1`；Chrome 136+ 要求配独立 `--user-data-dir`（`start.ps1` 已用独立 profile）。
- 服务和 Chrome 必须跑在「登录的桌面会话」（计划任务 `/it`）；ssh 的 session 0 看不到桌面。

## 许可

- 本包：MIT（见 `LICENSE`）
- 桌面工具来自 [windows-mcp](https://github.com/CursorTouch/Windows-MCP)（MIT）；浏览器部分依赖 [Playwright](https://github.com/microsoft/playwright)（Apache-2.0）
