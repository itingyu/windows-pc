# windows-pc · start Playwright MCP
# Starts Chrome (dedicated profile + CDP on 127.0.0.1) if needed, then serves
# @playwright/mcp over Streamable HTTP (default http://100.64.0.4:8931/mcp).
# Run from a scheduled task that is created with /it (interactive desktop session).
param(
  [string]$BindHost = '100.64.0.4',
  [int]$Port = 8931,
  [int]$CdpPort = 9222,
  [string]$DataDir = (Join-Path $env:USERPROFILE 'playwright-mcp'),
  [string]$ChromePath = ''
)

$ErrorActionPreference = 'Continue'
New-Item -ItemType Directory -Force $DataDir | Out-Null
$log = Join-Path $DataDir 'server.log'
function Log($m) { "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] $m" | Out-File -Append -Encoding utf8 $log }

if (-not $ChromePath) {
  foreach ($p in @(
      "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
      "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
      "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe")) {
    if (Test-Path $p) { $ChromePath = $p; break }
  }
}
if (-not $ChromePath) { Log 'chrome not found'; throw 'Chrome not found; pass -ChromePath' }

$npmRoot = (& npm.cmd root -g 2>$null | Select-Object -First 1)
if (-not $npmRoot) { Log 'npm root -g failed'; throw 'npm not on PATH' }
$mcpCli = Join-Path $npmRoot.Trim() '@playwright\mcp\cli.js'
if (-not (Test-Path $mcpCli)) { throw "Playwright MCP not installed ($mcpCli) — run: npm i -g @playwright/mcp" }

# stop leftovers from a previous run of this script
Get-CimInstance Win32_Process |
  Where-Object { $_.Name -eq 'node.exe' -and $_.CommandLine -like '*@playwright*mcp*cli.js*' } |
  ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } catch {} }

$profileDir = Join-Path $DataDir 'profile'
$cdpUp = $false
try {
  $r = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$CdpPort/json/version" -TimeoutSec 2
  $cdpUp = ($r.StatusCode -eq 200)
} catch {}

if (-not $cdpUp) {
  Log "launching chrome with --remote-debugging-port=$CdpPort"
  Start-Process -FilePath $ChromePath -ArgumentList @(
    "--remote-debugging-port=$CdpPort",
    "--user-data-dir=$profileDir",
    '--no-first-run',
    '--no-default-browser-check'
  )
  for ($i = 0; $i -lt 40 -and -not $cdpUp; $i++) {
    Start-Sleep -Milliseconds 500
    try {
      $r = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$CdpPort/json/version" -TimeoutSec 2
      $cdpUp = ($r.StatusCode -eq 200)
    } catch {}
  }
}

Log "cdp up=$cdpUp; serving playwright mcp on ${BindHost}:$Port"
& node $mcpCli --port $Port --host $BindHost --allowed-hosts "${BindHost}:$Port" --cdp-endpoint "http://127.0.0.1:$CdpPort" *>> $log
