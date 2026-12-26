---
name: windows-pc
description: "操控 Windows 台式机（desktop-cr0ou09 / 100.64.0.4）的桌面、原生应用和 Chrome 浏览器：统一 MCP 服务 windows-pc（http://100.64.0.4:8931/mcp，Bearer）。桌面/应用用 windows-mcp 工具（Snapshot 读 UIA 树、Click、Type、Screenshot、App、PowerShell、Clipboard、Registry…），网页用 browser_* 工具（browser_navigate、browser_snapshot、browser_click、browser_take_screenshot…）。触发词：Windows 桌面、电脑上点一下、电脑键鼠、打开电脑上的应用、电脑截屏、看电脑屏幕、windows-mcp、windows-pc、Windows 浏览器、电脑浏览器、browser_navigate、browser_snapshot…"
version: 2.0.0
---

# windows-pc（统一 MCP，端口 8931）

一个 FastMCP 进程 = 桌面工具（windows-mcp 0.8.5 的 20 个）+ 浏览器工具（本包 Playwright 的 14 个 `browser_*`）。**一个 URL、一个 Bearer**。

- MCP：`http://100.64.0.4:8931/mcp`，Header `Authorization: Bearer <key>`
- 管理：计划任务 `MinisWindowsPC`（`/it` 登录自启，桌面会话）；重启 `schtasks /run /tn MinisWindowsPC`
- 数据目录：`H:\Users\itingyu\windows-pc\`：`key.txt`（Bearer）、`server.log`
- Chrome：CDP `127.0.0.1:9222`，独立 profile；`start.ps1` 负责拉起，服务也能自动拉起
- 另一台机/运维：`aliyun1-ops` 的 `ssh-hosts.sh run win '<ps>'`；装/改用仓库 `H:\Users\itingyu\repos\windows-pc`（`uv tool install`）

## 选工具（先判断目标）

| 要做的事 | 用 |
|:--|:--|
| 看/点网页、填表单、开网址、网页截图 | `browser_*`（服务内 Playwright → 那个 Chrome 窗口） |
| 桌面、任务栏、资源管理器、任意原生应用、启动/杀进程、注册表、剪贴板 | windows-mcp 工具（`Snapshot`、`Click`、`Type`、`App`、`PowerShell`…） |

## 浏览器 `browser_*`（14 个）

- 流程：`browser_navigate(url)` → `browser_snapshot()`（拿 `ref`：`[e3] button "登录"`）→ `browser_click(ref="e3")` / `browser_type(ref, text, submit)` → 再 snapshot。
- **ref 是快照时打到元素上的 `data-winpc-ref`**，页面跳转/刷新/新快照后旧 ref 失效 → 报错就重新 `browser_snapshot`。
- `browser_snapshot(include_text=true)` 附带正文（读内容用）；`browser_take_screenshot(full_page, ref)` 返回 PNG 图片（会进上下文，省着用）。
- `browser_fill_form(fields=[{"ref":"e1","value":"..."}])` 批量填；`browser_select_option(ref, values=[...])` 下拉；`browser_hover / browser_press_key / browser_evaluate(function) / browser_wait_for(time_seconds|text|text_gone) / browser_navigate_back`。
- 标签页：`browser_tabs`：`action=list|new|select|close`，`index`（从 0 起）、`new` 可带 `url`；`browser_navigate(new_tab=true)` 也可开新页。
- `browser_console_messages(limit)` 看控制台；`alert/confirm` 会被自动 dismiss，文字记在 snapshot 末尾的 `### Last dialog`。
- 无头脚本不用它——直接用 `shell_execute` + curl/httpx。

## 桌面 windows-mcp 工具（20 个）

`App, DisplayInventory, FileSystem, PowerShell, Snapshot, Screenshot, Click, Type, Scroll, Move, Shortcut, Wait, WaitFor, Scrape, MultiSelect, MultiEdit, Clipboard, Process, Notification, Registry`

- 定位：`Snapshot` 读 UI Automation 树（文本、轻）；`Screenshot` 截图进上下文（只在真需要看画面时用）；`Click/Type` 优先按 Snapshot 里的元素/坐标。
- `Type` 中文别逐字符打：`Clipboard` 写入后 `Shortcut` Ctrl+V。
- `PowerShell` 工具做批量/查状态；长脚本仍走 `shell_execute` ssh（`/it` 会话限制见坑）。
- 策略：默认 loose（直接点/输入）；`PowerShell`、`App launch`、kill 等要更谨慎，先确认用户意图。

## 常见坑

- **会话**：服务和 Chrome 都跑在登录桌面会话（`/it` 计划任务）。ssh 的 session 0 看不到桌面，GUI 操作会失败或空结果。
- **Chrome**：CDP 只绑 `127.0.0.1:9222`（对 tailnet 不开放）；别用日常 Chrome 的 profile 起调试端口；这个 profile 是独立的，网站要登录一次。
- **鉴权**：无 Bearer 夹带 401 正常；403 是 IP 白名单（`--ip-allowlist 100.64.0.0/10`）。key 在 `H:\Users\itingyu\windows-pc\key.txt`。
- 服务挂了看 `H:\Users\itingyu\windows-pc\server.log`；`schtasks /end`+`/run` 重启；Chrome 被关掉会被 `start.ps1` 重新拉起。
