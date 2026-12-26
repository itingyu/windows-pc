<#
  windows-pc-mcp · install.ps1
  Default: pip-install this repo for the current user. No admin rights, no auto-start,
  no firewall changes, no system-level anything.
  Optional (only when you ask for them):
    -AutoStart           register a per-user logon scheduled task (no admin normally)
    -FirewallRule        add an inbound TCP rule for -Port (needs an elevated shell + -AllowCidr)
    -UseUv               use `uv tool install` instead of pip
#>
param(
  [string]$RepoPath = '',
  [string]$BindHost = '127.0.0.1',
  [int]$Port = 47831,
  [int]$CdpPort = 47822,
  [string]$AllowCidr = '',
  [string]$TaskName = 'WindowsPCMCP',
  [string]$DataDir = (Join-Path $env:USERPROFILE 'windows-pc'),
  [string]$ToolSet = 'all',        # all | browser | desktop
  [string]$ExcludeTools = '',      # comma separated tool names to leave out
  [switch]$BriefTools,
  [switch]$UseUv,
  [switch]$NoAuth,
  [switch]$AutoStart,
  [switch]$FirewallRule,
  [switch]$SkipInstall
)
$ErrorActionPreference = 'Stop'
function Test-PythonExe([string]$exe) {
  if (-not $exe -or -not (Test-Path $exe)) { return $false }
  try { & $exe -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 2)" 2>$null; return ($LASTEXITCODE -eq 0) } catch { return $false }
}
function Find-Python {
  foreach ($n in @('python', 'python3')) {
    $c = Get-Command $n -ErrorAction SilentlyContinue
    if ($c -and (Test-PythonExe $c.Source)) { return $c.Source }
  }
  $pl = Get-Command py -ErrorAction SilentlyContinue
  if ($pl) {
    try {
      $out = & $pl.Source -3 -c "import sys; print(sys.executable)" 2>$null
      $exe = (("$out" -split "`r?`n") | Where-Object { $_.Trim() } | Select-Object -First 1)
      if ($exe -and (Test-PythonExe $exe.Trim())) { return $exe.Trim() }
    } catch {}
  }
  return $null
}
if (-not $RepoPath) { $RepoPath = Split-Path -Parent $PSScriptRoot }
$startScript = Join-Path $RepoPath 'scripts\start.ps1'
if (-not (Test-Path $startScript)) { throw "start.ps1 not found: $startScript" }
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$pyExe = Find-Python
if (-not $pyExe) { throw 'Python 3.12+ not found (tried python, python3, py -3). Install Python first, then re-run.' }

if (-not $SkipInstall) {
  if ($UseUv) {
    $uvPath = (Get-Command uv -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (-not $uvPath) { $d = Join-Path (Split-Path $pyExe) 'Scripts\uv.exe'; if (Test-Path $d) { $uvPath = $d } }
    if (-not $uvPath) { & $pyExe -m pip install --quiet -U uv; $d = Join-Path (Split-Path $pyExe) 'Scripts\uv.exe'; if (Test-Path $d) { $uvPath = $d } }
    if (-not $uvPath) { throw 'uv not found; omit -UseUv to use pip.' }
    "== uv tool install $RepoPath"
    & $uvPath tool install --force $RepoPath
    if ($LASTEXITCODE -ne 0) { throw 'uv tool install failed' }
  } else {
    "== pip install $RepoPath  (python: $pyExe)"
    & $pyExe -m pip install --quiet --upgrade $RepoPath
    if ($LASTEXITCODE -ne 0 -and -not $isAdmin) {
      "== retry with --user (non-admin)"
      & $pyExe -m pip install --quiet --upgrade --user $RepoPath
    }
    if ($LASTEXITCODE -ne 0) { throw 'pip install failed (if this is a system Python, pass -UseUv or install per-user).' }
  }
}

$argsBase = "-BindHost $BindHost -Port $Port -CdpPort $CdpPort"
if ($AllowCidr) { $argsBase += " -AllowCidr $AllowCidr" }
if ($ToolSet -and $ToolSet -ne 'all') { $argsBase += " -ToolSet $ToolSet" }
if ($ExcludeTools) { $argsBase += " -ExcludeTools `"$ExcludeTools`"" }
if ($BriefTools) { $argsBase += ' -BriefTools' }
if ($NoAuth) { $argsBase += ' -NoAuth' }
$manual = 'powershell -NoProfile -ExecutionPolicy Bypass -File "' + $startScript + '" ' + $argsBase

if ($AutoStart) {
  "== logon task $TaskName (optional; per-user, interactive session)"
  # Task actions are limited to 261 chars: run a tiny per-user launcher .cmd instead of the full command line.
  New-Item -ItemType Directory -Force $DataDir | Out-Null
  $launcher = Join-Path $DataDir 'start-launcher.cmd'
  $line = '@echo off
powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $startScript + '" ' + $argsBase + "
"
  [IO.File]::WriteAllText($launcher, $line, [Text.Encoding]::ASCII)
  $tr = 'cmd.exe /c "' + $launcher + '"'
  & schtasks /create /tn $TaskName /tr $tr /sc onlogon /it /f
  if ($LASTEXITCODE -eq 0) { & schtasks /run /tn $TaskName | Out-Null; "== started through the task" }
  else { "WARN: could not register the task (non-admin shell?). Start it manually: $manual" }
} else {
  "== auto-start: not set up (optional - pass -AutoStart to register a logon task)"
}

if ($FirewallRule) {
  if (-not $AllowCidr) { "WARN: -FirewallRule needs -AllowCidr <cidr>; skipped" }
  elseif (-not $isAdmin) { "WARN: firewall needs an elevated shell; skipped (network can be limited by network settings instead)" }
  else {
    "== firewall: TCP $Port inbound from $AllowCidr only (optional)"
    & netsh advfirewall firewall delete rule name=$TaskName | Out-Null
    & netsh advfirewall firewall add rule name=$TaskName dir=in action=allow protocol=TCP localport=$Port remoteip=$AllowCidr | Out-Null
  }
} else {
  "== firewall: untouched (optional -FirewallRule -AllowCidr <cidr>, elevated shell only)"
}

""
"Done."
"MCP endpoint : http://${BindHost}:${Port}/mcp   (Authorization: Bearer <key>)"
"Start        : $manual"
"Stop         : powershell -NoProfile -ExecutionPolicy Bypass -File ""$(Join-Path $RepoPath 'scripts\stop.ps1')"" -Port $Port -CdpPort $CdpPort"
"Uninstall    : powershell -NoProfile -ExecutionPolicy Bypass -File ""$(Join-Path $RepoPath 'scripts\uninstall.ps1')"""
"Data         : %USERPROFILE%\windows-pc  (key.txt, server.log, Chrome profile in %LOCALAPPDATA%\windows-pc-mcp)"
