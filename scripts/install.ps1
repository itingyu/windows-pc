<#
  windows-pc-mcp · install.ps1
  - installs this repo as a uv tool (console script: windows-pc-mcp)
  - registers scheduled task "WindowsPCMCP" (logon, interactive desktop session)
  - optionally adds a firewall rule: TCP <Port> inbound only from <AllowCidr>
  Run in an elevated PowerShell:
    powershell -ExecutionPolicy Bypass -File scripts\install.ps1
  Examples:
    .\install.ps1                              # local only (127.0.0.1), no firewall rule
    .\install.ps1 -BindHost 0.0.0.0 -AllowCidr 192.168.1.0/24   # LAN clients only
#>
param(
  [string]$BindHost = '127.0.0.1',
  [int]$Port = 8931,
  [string]$AllowCidr = '',
  [string]$TaskName = 'WindowsPCMCP',
  [string]$RepoPath = '',
  [string]$ToolSet = 'all',
  [string]$ExcludeTools = '',
  [switch]$BriefTools,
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
  "== scheduled task $TaskName (at logon, interactive session)"
  $taskArgs = '-BindHost ' + $BindHost + ' -Port ' + $Port
  if ($AllowCidr) { $taskArgs += ' -AllowCidr ' + $AllowCidr }
  if ($ToolSet -and $ToolSet -ne 'all') { $taskArgs += ' -ToolSet ' + $ToolSet }
  if ($ExcludeTools) { $taskArgs += ' -ExcludeTools "' + $ExcludeTools + '"' }
  if ($BriefTools) { $taskArgs += ' -BriefTools' }
  $tr = 'powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $startScript + '" ' + $taskArgs
  & schtasks /create /tn $TaskName /tr $tr /sc onlogon /it /f

  if ($AllowCidr) {
    "== firewall: TCP $Port inbound from $AllowCidr only"
    & netsh advfirewall firewall delete rule name=$TaskName | Out-Null
    & netsh advfirewall firewall add rule name=$TaskName dir=in action=allow protocol=TCP localport=$Port remoteip=$AllowCidr | Out-Null
  } else {
    "== no firewall rule (AllowCidr empty; keep traffic local or restrict it yourself)"
  }

  "== start"
  & schtasks /run /tn $TaskName
}

""
"Done."
"MCP endpoint : http://${BindHost}:${Port}/mcp   (Authorization: Bearer <key>)"
"Key file     : $env:USERPROFILE\windows-pc\key.txt   (created by start.ps1)"
"Log          : $env:USERPROFILE\windows-pc\server.log"
