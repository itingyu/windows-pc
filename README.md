# windows-pc-mcp

**一个 MCP 服务、一个端口、一个包**：Windows 桌面操作 + Chrome 浏览器操作，全部 Python。

- **唯一工具包 `windows_pc_mcp`（没有二级包层）** —— 桌面 20 工具 + 浏览器 26 工具都在这一个包里，统一由 `windows_pc_mcp.tools.register_all` 注册。
- **桌面 / 原生应用（20 个工具）** —— 内联的 [CursorTouch/Windows-MCP](https://github.com/CursorTouch/Windows-MCP) 0.8.5 源码（MIT，保留 LICENSE），摊平在本包各子模块（`desktop/`、`tree/`、`uia/`、`powershell/`…）；`App / DisplayInventory / FileSystem / PowerShell / Snapshot / Screenshot / Click / Type / Scroll / Move / Shortcut / Wait / WaitFor / Scrape / MultiSelect / MultiEdit / Clipboard / Process / Notification / Registry`
- **Chrome 浏览器（26 个 `browser_*` 工具）** —— `src/windows_pc_mcp/browser/`（`browser` 子包）：**按 Playwright MCP 后端（TypeScript）逐项重写的纯 Python 实现**，不依赖 Node/`@playwright/mcp`。用 Playwright（async）+ CDP 驱动本机 Chrome。
- **一套架构**：`Runtime`（同一个 lifespan 初始化 Desktop / WatchDog / Analytics / Browser）+ 同一个 `FastMCP` 实例 + 同一套鉴权中间件（Bearer 令牌，可选 IP 白名单，取自 `infrastructure/security.py`）。

```
MCP client ── HTTP /mcp (Bearer) ──► windows-pc-mcp (FastMCP, :47831)
                                      └─ windows_pc_mcp 包（46 tools，tools.register_all）
                                           ├─ 桌面 20 工具 ── UIA COM / Win32 ──► 桌面、原生应用
                                           └─ browser 子包（26 工具）── CDP 127.0.0.1:47822 ─► Chrome
```

> 架构图：`docs/architecture.svg`（渲染版 `docs/architecture.png`）

## 目录

```
src/windows_pc_mcp/
  __main__.py            click CLI：serve [--host --port --auth-key([-file]) | --no-auth] --ip-allowlist --cdp-url --chrome-path ...]
  config.py              Settings（默认只绑 127.0.0.1；IP 白名单默认为空）
  security.py            复用桌面中间件搭 HTTP 中间件（Bearer + IP 白名单 + OPTIONS/预检）
  server.py              Runtime + lifespan（Desktop / WatchDog / Analytics / Browser）+ 注册全部工具（tools.register_all）
  desktop/ tree/ uia/ powershell/ process/ registry/ vdm/ watchdog/ filesystem/ infrastructure/
                        桌面 20 工具源码（内联自 Windows-MCP 0.8.5，MIT；见 LICENSE.windows-mcp）
  tools/                桌面工具注册入口 register_all（同时注册 browser 子包）
  browser/              浏览器 26 工具（Python 移植自 Playwright MCP backend）
    context.py          BrowserContext：CDP 连接 / 自动拉起 Chrome / Tab 同步 / tabs / resize / close
    tab.py              Tab：叙事式操作、aria 快照(mode="ai")、ref 解析（get_by_ref）、网络/控制台记录、对话框/文件选择器模态
    tools.py            26 个 browser_* MCP 工具（参数与 Playwright MCP 对齐）
scripts/install.ps1      pip 安装（默认；`-UseUv` 可选 uv）；不加管理员要求、不自启、不动防火墙
scripts/start.ps1        确保 Chrome(CDP) → 启动 windows-pc-mcp（手动 / 可选计划任务共用）
scripts/stop.ps1         停止服务 + 其 Chrome（按端口找监听进程，无管理员）
scripts/uninstall.ps1    卸载（停服务/删可选任务与规则/pip uninstall/可选 -PurgeData）
scripts/make-portable.ps1 构建绿色便携版（依赖进 vendor/，数据进 data/，零安装零管理员零自启）
docs/                    架构图 svg/png
pyproject.toml           依赖 = 桌面原依赖 + playwright>=1.66（不依赖 windows-mcp / Node）
```

## 安装（Windows；不需要管理员）

前置：Python 3.12+（任意来源；脚本按 `python` → `python3` → `py -3` 查找，不要求 uv）、**系统已装的 Chrome**（直接用它，不另装、也不下载 Playwright 自带浏览器；找不到时 `--chrome-path` 指定）。

默认什么都不碰系统：**不要求管理员、不注册开机自启、不改防火墙**；只做 `pip install` 到当前用户环境：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
# 等价于：python -m pip install --upgrade <本目录>，然后按提示手动启动
```

需要时才明确加可选开关：

| 可选开关 | 作用 | 备注 |
|:--|:--|:--|
| `-AutoStart` | 建**当前用户**登录任务 `WindowsPCMCP`（`/it` 交互桌面会话）并立即启动 | 不传 = 不创建任何任务；删：`schtasks /delete /tn WindowsPCMCP /f` 或 uninstall |
| `-FirewallRule -AllowCidr <cidr>` | 加 `TCP 47831` 入站规则只放行该网段（规则名 `WindowsPCMCP`） | 仅在管理员 shell 生效；不传 = 不动防火墙；通常直接绑定网卡 + 上级网络/代理控制即可 |
| `-UseUv` | 用 `uv tool install` 代替 pip | uv 不存在会先 `pip install uv` |
| `-BindHost / -Port / -CdpPort / -ToolSet / -ExcludeTools / -BriefTools` | 传给 `start.ps1` 的默认值 | 默认 `127.0.0.1:47831`、CDP `127.0.0.1:47822` |

**启停（都不需要管理员）**

> 免认证：`scripts\start.ps1 -NoAuth`（等价 CLI `serve --no-auth`）；`-NoAuth` 下不校验 Bearer、不读写 key 文件。

```powershell
# 启动（默认本机回环；要用别的网卡/端口： -BindHost 0.0.0.0 -Port 47831）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1

# 停止：服务 + 它拉起的 Chrome（-KeepChrome 保留 Chrome）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1
```

`start.ps1` 默认值：`-BindHost 127.0.0.1 -Port 47831 -CdpPort 47822 -AllowCidr '' -ToolSet all`；Chrome profile 在 `%LOCALAPPDATA%\windows-pc-mcp\chrome-profile`，数据目录 `%USERPROFILE%\windows-pc`（`key.txt` 首次自动生成、`server.log`）。要对其它机器提供访问，启动时显式 `-BindHost 0.0.0.0 -AllowCidr <网段>`（`AllowCidr` 作为 `--ip-allowlist` 传给服务）。

**卸载**

```powershell
powershell -ExecutionPolicy Bypass -File scripts\uninstall.ps1
# 一并删除数据/key/Chrome profile/截图缓存：
powershell -ExecutionPolicy Bypass -File scripts\uninstall.ps1 -PurgeData
```
流程：停服务/Chrome → 删可选登录任务 → 删可选防火墙规则（这条需要管理员，不是就跳过并提示）→ `pip uninstall windows-pc-mcp`（`-UseUv` 时走 uv）→ 数据保留（除非 `-PurgeData`）。

**绿色便携版（零安装、零管理员、零自启）**

```powershell
powershell -ExecutionPolicy Bypass -File scripts\make-portable.ps1
# → dist\windows-pc-mcp-<version>-portable\ 与 .zip
```
- 结构：`vendor\`（pip `--target` 安装的本包 + 全部依赖）、`data\`（key/日志/Chrome profile）、`start.ps1`/`Start.cmd`、`stop.ps1`/`Stop.cmd`、`scripts\`
- 运行：机器上只要有 Python 3.12+，双击 `Start.cmd` 即用（`PYTHONPATH=vendor python -m windows_pc_mcp`）；不写 `site-packages`、不改系统；删文件夹即卸载
- 默认 `127.0.0.1:47831`；传 `-BindHost`/`-AllowCidr`/`-ChromePath` 等同 `start.ps1`；不注册任务/不改防火墙

工具面按需裁剪（省 token / 减少固定 schema 开销）：

| 选项 (`serve` / `start.ps1` / `install.ps1`) | 作用 |
|:--|:--|
| `--tools all\|browser\|desktop`（`-ToolSet`） | 只挂浏览器工具（26 个）或只挂桌面工具（20 个）；默认 `all`（46 个） |
| `--exclude-tools Registry,Notification`（`-ExcludeTools`） | 按工具名排除低频工具 |
| `--brief-tools`（`-BriefTools`） | 工具描述截成首句（实测 46 个工具描述合计 1.1 万字符 → 3.1 千字符） |

## 接入 MCP 客户端

- URL：`http://<host>:47831/mcp`（本机就是 `http://127.0.0.1:47831/mcp`）
- Header：`Authorization: Bearer <key>`；key 在 `%USERPROFILE%\windows-pc\key.txt`
- **免认证模式**：启动时加 `--no-auth`（`start.ps1 -NoAuth` / `install.ps1 -NoAuth` / 便携 `Start.cmd -NoAuth`）；服务不校验 Bearer，也不会生成/读取 `key.txt`。仅建议配合 `127.0.0.1` 或可信内网/防火墙使用；非回环地址会打印 WARN
- 无令牌 → 401；不在 `--ip-allowlist` 里 → 403

通用 Streamable HTTP MCP 客户端配置（占位符按实际填）：
```json
{
  "mcpServers": {
    "windows-pc": {
      "url": "http://127.0.0.1:47831/mcp",
      "headers": { "Authorization": "Bearer <key.txt 里的值>" }
    }
  }
}
```

自检：
```powershell
curl.exe -sS -o NUL -w "%{http_code}\n" http://127.0.0.1:47831/mcp   # 401（无令牌）是对的
```

## 工具清单（共 46 个）

桌面（`tools/`，名字不变）：
`App, DisplayInventory, FileSystem, PowerShell, Snapshot, Screenshot, Click, Type, Scroll, Move, Shortcut, Wait, WaitFor, Scrape, MultiSelect, MultiEdit, Clipboard, Process, Notification, Registry`

浏览器（`browser/tools.py`，26 个；参数与 Playwright MCP 对齐）：

| 工具 | 作用 / 参数 |
|:--|:--|
| `browser_navigate` | `url` |
| `browser_navigate_back` | 后退 |
| `browser_snapshot` | ARIA 快照（Playwright `aria_snapshot(mode="ai")`，带 `[ref=e3]` / `[ref=f1e15]`）；`target`(ref/selector)、`depth`、`boxes`、`max_chars`（默认 8000，0=不限）、`filename`（落盘完整快照） |
| `browser_click` | `target`(ref/selector)、`element`、`doubleClick`、`button`、`modifiers` |
| `browser_type` | `target`、`text`、`element`、`submit`、`slowly` |
| `browser_fill_form` | `fields: [{name, type: textbox/checkbox/radio/combobox/slider, target, value}]` |
| `browser_select_option` | `target`、`values[]`、`element` |
| `browser_hover` / `browser_drag` | `target` / `startTarget,endTarget`（+ `element` 描述） |
| `browser_press_key` | `key` |
| `browser_evaluate` | `function`（JS 函数）、可选 `target`、`element`、`filename`、`format` |
| `browser_take_screenshot` | `target`、`type`(默认 jpeg，另 png)、`quality`(60)、`max_width`(1280)、`return_mode`(`file` 默认，只回路径；`inline` 才内联 image)、`filename`、`fullPage`、`scale`、`omitBackground` |
| `browser_wait_for` | `time`(秒)、`text`、`textGone` |
| `browser_tabs` | `action: list/new/select/close`、`index`、`url` |
| `browser_close` | 关闭当前标签页 |
| `browser_resize` | `width`、`height`（CDP `Browser.setWindowBounds`，失败回退 viewport） |
| `browser_handle_dialog` | `accept`、`promptText` |
| `browser_emulate_media` | `colorScheme`、`reducedMotion`、`forcedColors`、`contrast` |
| `browser_file_upload` | `paths[]`（在 file chooser 弹出后） |
| `browser_drop` | `target`、`paths[]`、`data`（把文件/数据拖进目标元素） |
| `browser_find` | `text` / `regex`：在 ARIA 快照里找并截取上下文 |
| `browser_console_messages` | `level`、`limit`（默认 50，0=全部；连续重复折叠 `(xN)`，单条文本截 500 字符） |
| `browser_network_requests` | `static`(默认隐藏静态资源)、`filter`(正则)、`limit`（默认 30，0=全部）、`filename`（保存完整列表） |
| `browser_network_request` | `index`、`part`(request/response/body/all)、`filename` |
| `browser_run_code_unsafe` | `code`：`async def` 函数体（可用 `page`、`context`，`return` 返回） |
| `browser_batch` | `steps: [{action, ...args}]`：一次执行多步（`navigate`、`navigate_back`、`click`、`type`、`fill_form`、`select_option`、`hover`、`drag`、`press_key`、`evaluate`、`wait_for`），一步一往返之外只回一份最终快照；遇 dialog 停并回 `### Modal state`，遇错停在出错步骤 |

要点：
- **ref 由 Playwright 原生 AI 快照产生**（`e3` 或带帧前缀 `f1e15`），用 `page.get_by_ref()` 解析；页面跳转/刷新后旧 ref 失效，重新 `browser_snapshot`。
- **模态状态**：出现 JS dialog / file chooser 时，触发它的动作会**立即返回** `### Modal state`（不再等 8 秒超时），其它工具报 `Tool blocked: a alert dialog is open…`；处理 `browser_handle_dialog` / `browser_file_upload` 后恢复。
- **网络/控制台**：每个 Tab 用 `page.on("request"/"response"/"requestfailed"/"console")` 记录，均最多 1000 条（网络条目用 `id(request)` 字典 O(1) 查找，满后挤掉最旧）；`network_request(part="body")` 拉响应正文前 5000 字符，`Content-Length > 1 MB` 直接跳过。
- **串行化**：所有 `browser_*` 调用经 `BrowserContext.lock` 排队执行（多会话/并发调用不会抢同一 Tab）；对话框/文件选择器期间 `browser_tabs`/`browser_resize`/`browser_close` 也会被守卫拦截。
- **批量**：`browser_batch(steps)` 顺序执行多步后只回一份汇总 + 最终快照（`evaluate` 每步结果截 300 字符）；步骤在开始前全部按签名校验，动作未知/参数不对直接报错不执行。
- 浏览器工具实现在 `browser/tab.py`（动作）与 `browser/context.py`（连接/标签页）；每个动作末尾自动附上最新页面快照，但快照默认裁剪到 8000 字符（环境变量 `WPC_SNAPSHOT_MAX_CHARS` 可调，`0` 不限），与上一份完全相同时只回 `(unchanged since the previous snapshot; refs above remain valid)`。
- `WPC_ACTION_SNAPSHOT=0` 可关掉动作后自动快照（需要时自己调 `browser_snapshot`）；`browser_snapshot(max_chars=0)` 或 `filename` 取完整快照。
- 默认输出面向省 token：截图落盘 JPEG 60/最长边 1280（`return_mode="inline"` 才进上下文）、console 取最后 50 条、network 取最后 30 条。
- `browser_fill_form` 的 `slider` 用 `evaluate` 设值并派发 `input`/`change`；关闭非当前标签页不会切走当前标签页。

## 桌面工具的省 token 默认（0.5.0）

- **Snapshot**：文本默认裁到 6000 字符（`max_chars=0` 全文）；默认 `use_vision=False` 不带图；开视觉时截图转 **JPEG q60、默认缩放 0.6**（`WINDOWS_MCP_SCREENSHOT_SCALE`，原来 1.0），**写入 `%TEMP%\windows-pc-mcp-shots\snap-*.jpg` 只回路径+大小+尺寸**，`return_mode="inline"` 才内联进上下文。`WINDOWS_MCP_MAX_TREE_ELEMENTS` 默认 200（原 500）。
- **Screenshot**：同样默认 JPEG q60 + 0.6 缩放 + 落盘回路径（`return_mode="inline"` 内联；`display=[0]` 只截一块屏）。
- **PowerShell**：输出默认截到 12,000 字符（`max_chars=0` 全文），超出附截断说明；建议重定向到文件再用 `FileSystem` 分段读。
- **FileSystem**：`mode='read'` 不传 `limit` 时默认只读前 200 行（`limit=0` 读全文，`offset/limit` 分段）；`list/search` 仍最多 500 条并提示截断。
- **Scrape**：原文回退（`use_sampling=False` / 不支持 sampling）截到 20,000 字符（`WPC_SCRAPE_MAX_CHARS` 可调），超出附说明。
- 其余老用法兼容；需要完整结果时用上述 `0` / `return_mode="inline"` 参数。

## 安全

- 默认只绑 `127.0.0.1`；对其它设备开放时显式指定监听地址（`--host` / `-BindHost`），并用 `--ip-allowlist` / `-AllowCidr` 限制来源网段。不要把端口直接暴露到公网；跨网络访问请套 VPN / 反向代理（HTTPS）。
- 默认 Bearer 必开（`--auth-key-file` 传文件，避免令牌出现在命令行）；`--auth-key` 也可但会出现在进程命令行；`--no-auth` 可显式关闭（仅限回环或可信网络）。
- 遥测默认关闭（Windows-MCP 上游默认开 PostHog）；需要时设 `ANONYMIZED_TELEMETRY=true` 才启用。
- `browser_evaluate` / `browser_run_code_unsafe` / `PowerShell` 是真执行代码；`run_code_unsafe` 跑在服务进程里，等价于本机 Python。
- Chrome 的 CDP 47822 仅绑 `127.0.0.1`；Chrome 136+ 要求配独立 `--user-data-dir`（`start.ps1` 已用独立 profile）。
- 服务和 Chrome 必须跑在「已登录的交互桌面会话」；ssh / 服务这类 session 0 看不到桌面（可手动在桌面终端启动，或可选 `-AutoStart` 的登录任务）。

## 许可

- 本包：MIT（见 `LICENSE`）
- `src/windows_pc_mcp/LICENSE.windows-mcp`：MIT，Copyright (c) 2025 JEOMON GEORGE（Windows-MCP 0.8.5 的 LICENSE，保留）
- 浏览器部分依赖 [Playwright Python](https://github.com/microsoft/playwright-python)（Apache-2.0）；工具面/行为移植自 [microsoft/playwright-mcp](https://github.com/microsoft/playwright-mcp)（Apache-2.0）
