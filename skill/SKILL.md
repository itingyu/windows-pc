---
name: windows-pc
description: "操控 Windows 台式机（desktop-cr0ou09 / 100.64.0.4）的桌面、原生应用和 Chrome 浏览器：统一 MCP 服务 windows-pc（http://100.64.0.4:8931/mcp，Bearer，windows-pc-mcp 0.3.1：一个 Python 包 + 一个 FastMCP 进程）。桌面用 desktop_core（Windows-MCP 0.8.5 源码内联）的 Snapshot/Screenshot/Click/Type/App/PowerShell/Clipboard/Registry 等 20 个工具；网页用 Python 重写的 25 个 browser_* 工具（browser_navigate、browser_snapshot、browser_click、browser_type、browser_take_screenshot、browser_network_requests…）。触发词：Windows 桌面、电脑上点一下、电脑键鼠、打开电脑上的应用、电脑截屏、看电脑屏幕、windows-mcp、windows-pc、Windows 浏览器、电脑浏览器、browser_navigate、browser_snapshot…"
version: 3.0.0
---

# windows-pc（统一 MCP，端口 8931）

一个 Python 包 `windows_pc_mcp`（0.3.0）＝ 一个 FastMCP 进程 ＝ 45 个工具：**桌面 20 个**（`desktop_core/`，内联 Windows-MCP 0.8.5 源码）+ **浏览器 25 个 `browser_*`**（`browser/`，Playwright MCP 后端的纯 Python 重写，Playwright async + CDP）。**一个 URL、一个 Bearer**；源码在本机 `H:\Users\itingyu\repos\windows-pc`（改动后 `uv tool install --force` 重装 + `schtasks /run /tn MinisWindowsPC`）。

- MCP：`http://100.64.0.4:8931/mcp`，Header `Authorization: Bearer <key>`
- 管理：计划任务 `MinisWindowsPC`（`/it` 登录自启，桌面会话）；重启 `schtasks /run /tn MinisWindowsPC`
- 数据目录：`H:\Users\itingyu\windows-pc\`：`key.txt`（Bearer）、`server.log`
- Chrome：CDP `127.0.0.1:9222`，独立 profile `H:\Users\itingyu\playwright-mcp\profile`；`start.ps1` 负责拉起，服务也能自动拉起
- 运维：`aliyun1-ops` 的 `ssh-hosts.sh run win '<ps>'`

## 选工具（先判断目标）

| 要做的事 | 用 |
|:--|:--|
| 看/点网页、填表单、开网址、网页截图、抓请求 | `browser_*`（服务内 Playwright → 那个 Chrome 窗口） |
| 桌面、任务栏、资源管理器、任意原生应用、启动/杀进程、注册表、剪贴板 | 桌面工具（`Snapshot`、`Click`、`Type`、`App`、`PowerShell`…） |

## 浏览器 `browser_*`（25 个，Python 版）

- 基本流程：`browser_navigate(url)` → `browser_snapshot()`（Playwright ARIA 快照，带 `[ref=e3]` 或 `[ref=f1e15]`）→ `browser_click(target="e3")` / `browser_type(target="e3", text=…)` → 再 snapshot（动作返回里自带新快照）。
- **ref 用 Playwright 原生 `aria_snapshot(mode="ai")` + `page.get_by_ref()`**：页面跳转/刷新/新快照后旧 ref 失效 → 报 unknown/invalid ref 就重新 `browser_snapshot`。
- 快照/读取：`browser_snapshot(target?, depth?, boxes?, filename?)`；`browser_find(text|regex)` 在快照里搜上下文；`browser_take_screenshot(type="png"|"jpeg", fullPage, scale, target?, filename?)` 返回图片（进上下文，省着用）；`browser_console_messages(level)`；`browser_network_requests(static?, filter?, filename?)` → `browser_network_request(index, part=request|response|body|all)`。
- 交互：`browser_click(target, doubleClick?, button?, modifiers?)`、`browser_type(target, text, submit?, slowly?)`、`browser_fill_form(fields=[{name,type,target,value}])`、`browser_select_option(target, values[])`、`browser_hover(target)`、`browser_press_key(key)`、`browser_drag(startTarget, endTarget)`、`browser_drop(target, paths|data)`、`browser_file_upload(paths[])`。
- 导航/标签：`browser_navigate(url)`、`browser_navigate_back()`、`browser_tabs(action=list|new|select|close, index?, url?)`、`browser_close()`、`browser_wait_for(time|text|textGone)`。
- 页面控制：`browser_evaluate(function)` 执行 JS；`browser_resize(width, height)`；`browser_emulate_media(colorScheme, reducedMotion, forcedColors, contrast)`；`browser_run_code_unsafe(code)` 跑 Python Playwright（`async def` 函数体，可用 `page`/`context`，可 `return`）。
- **对话框 / 文件选择器**：alert/confirm/prompt 或 file chooser 弹出时，触发动作**立即返回 `### Modal state`**（不超时）；其它浏览器工具报 `Tool blocked: a alert dialog is open …` / `a file chooser is open`；用 `browser_handle_dialog(accept, promptText?)` 或 `browser_file_upload(paths)` 处理（`paths=[]` 取消）。
- 无头脚本不用它——直接用 `shell_execute` + curl/httpx。

## 桌面工具（20 个，windows-mcp 0.8.5 源码内联）

`App, DisplayInventory, FileSystem, PowerShell, Snapshot, Screenshot, Click, Type, Scroll, Move, Shortcut, Wait, WaitFor, Scrape, MultiSelect, MultiEdit, Clipboard, Process, Notification, Registry`

- 定位：`Snapshot` 读 UI Automation 树（文本、轻）；`Screenshot` 截图进上下文（只在真需要看画面时用）；`Click/Type` 优先按 Snapshot 里的元素/坐标。
- `Type` 中文别逐字符打：`Clipboard` 写入后 `Shortcut` Ctrl+V。
- `PowerShell` 工具做批量/查状态；长脚本仍走 `shell_execute` ssh（`/it` 会话限制见坑）。
- 默认 loose 策略（直接点/输入）；`PowerShell`、`App launch`、kill 等先确认用户意图。

## 常见坑

- **会话**：服务和 Chrome 都跑在登录桌面会话（`/it` 计划任务）。ssh 的 session 0 看不到桌面，GUI 操作会失败或空结果。
- **Chrome**：CDP 只绑 `127.0.0.1:9222`（对 tailnet 不开放）；别用日常 Chrome 的 profile 起调试端口；独立 profile 的网站要登录一次。
- **鉴权**：无 Bearer → 401 正常；403 是 IP 白名单（`--ip-allowlist 100.64.0.0/10`）。key 在 `H:\Users\itingyu\windows-pc\key.txt`。
- **挂起**：页面有 dialog/file chooser 没处理时浏览器工具被拦截——先 `browser_handle_dialog` / `browser_file_upload`。
- **ref 失效**：快照后导航/刷新/切标签，旧 ref 报错 → 重新 `browser_snapshot`。
- 服务挂了看 `H:\Users\itingyu\windows-pc\server.log`；`schtasks /end`+`/run` 重启；Chrome 被关掉会被 `start.ps1` 重新拉起。
- 并发：所有 `browser_*` 调用在服务端由 `BrowserContext.lock` 串行排队（`browser_wait_for` 长时间等待也会占锁）。
