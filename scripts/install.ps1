<#
  windows-pc-mcp · install.ps1
  - installs this repo as a uv tool (console script: windows-pc-mcp)
  - registers scheduled task "MinisWindowsPC" (logon, interactive desktop session)
  - adds a firewall rule: TCP <Port> inbound only from <AllowCidr>
  Run in an elevated PowerShell:
    powershell -ExecutionPolicy Bypass -File scripts\install.ps1
#>
param(
  [string]$BindHost = '100.64.0.4',
  [int]$Port = 8931,
  [string]$AllowCidr = '100.64.0.0/10',
  [string]$RepoPath = '',
  [switch]$SkipInstall,
  [switch]$SkipTasks
)
$ErrorActionPreference = 'Stop'
if (-not $RepoPath) { $RepoPath = Split-Path -Parent $PSScriptRoot }
$startScript = Join-Path $RepoPath 'scripts\start.ps1'
if (-not (Test-Path $startScript)) { throw "start.ps1 not found: $startScript" }

if (-not $SkipInstall) {
  $py = Get-Command python -ErrorAction SilentlyContinue
  if (-not $py) { $py = Get-Command python3 -ErrorAction SilentlyContinue }
  if (-not $py) { throw 'Python 3.12+ not found (a windows-mcp dependency).' }

  $uvPath = $null
  $uvCmd = Get-Command uv -ErrorAction SilentlyContinue
  if ($uvCmd) { $uvPath = $uvCmd.Source }
  if (-not $uvPath) {
    $direct = Join-Path (Split-Path $py.Source) 'Scripts\uv.exe'
    if (Test-Path $direct) { $uvPath = $direct }
  }
  if (-not $uvPath) {
    "== pip install uv"
    & $py.Source -m pip install --quiet -U uv
    $cands = @((Join-Path (Split-Path $py.Source) 'Scripts\uv.exe'))
    $cands += @(Get-ChildItem "$env:APPDATA\Python\*\Scripts\uv.exe" -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
    $uvPath = ($cands | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1)
  }
  if (-not $uvPath) { throw 'uv not found. Install uv: https://docs.astral.sh/uv/' }

  "== uv tool install $RepoPath"
  & $uvPath tool install --force $RepoPath
  if ($LASTEXITCODE -ne 0) { throw 'uv tool install failed' }
}

if (-not $SkipTasks) {
  "== scheduled task MinisWindowsPC (at logon, interactive session)"
  $tr = 'powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $startScript + '"'
  & schtasks /create /tn MinisWindowsPC /tr $tr /sc onlogon /it /f

  "== firewall: TCP $Port inbound from $AllowCidr only"
  & netsh advfirewall firewall delete rule name="MinisWindowsPC" | Out-Null
  & netsh advfirewall firewall add rule name="MinisWindowsPC" dir=in action=allow protocol=TCP localport=$Port remoteip=$AllowCidr | Out-Null

  "== start"
  & schtasks /run /tn MinisWindowsPC
}

""
"Done."
"MCP endpoint : http://${BindHost}:${Port}/mcp   (Authorization: Bearer <key>)"
"Key file     : $env:USERPROFILE\windows-pc\key.txt   (created by start.ps1)"
"Log          : $env:USERPROFILE\windows-pc\server.log"
