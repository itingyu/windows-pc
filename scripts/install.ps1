# windows-pc · one-shot installer (Windows, run in an elevated PowerShell)
#
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1
#
# Options: -BindHost 100.64.0.4  -PortPlaywright 8931  -PortWindows 8933
#          -AllowCidr 100.64.0.0/10  -SkipInstall  -SkipTasks
param(
  [string]$BindHost = '100.64.0.4',
  [int]$PortPlaywright = 8931,
  [int]$PortWindows = 8933,
  [string]$AllowCidr = '100.64.0.0/10',
  [switch]$SkipInstall,
  [switch]$SkipTasks
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$startPw  = Join-Path $here 'start-playwright-mcp.ps1'
$startWin = Join-Path $here 'start-windows-mcp.ps1'

if (-not $SkipInstall) {
  $npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
  if (-not $npm) { throw 'node/npm not found — install Node.js 20+ first' }
  Write-Host '== npm i -g @playwright/mcp'
  & $npm.Source i -g @playwright/mcp
  if ($LASTEXITCODE -ne 0) { throw 'npm install @playwright/mcp failed' }

  $py = Get-Command python -ErrorAction SilentlyContinue
  if (-not $py) { $py = Get-Command python3 -ErrorAction SilentlyContinue }
  if (-not $py) { throw 'python not found — install Python 3.10+ first' }

  $uvPath = $null
  $uvCmd = Get-Command uv -ErrorAction SilentlyContinue
  if ($uvCmd) { $uvPath = $uvCmd.Source }
  if (-not $uvPath) {
    Write-Host '== pip install uv'
    & $py.Source -m pip install --quiet -U uv
    $cands = @(
      (Join-Path (Split-Path $py.Source) 'Scripts\uv.exe'),
      (Get-ChildItem "$env:APPDATA\Python\*\Scripts\uv.exe" -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
    )
    foreach ($c in $cands) { if ($c -and (Test-Path $c)) { $uvPath = $c; break } }
  }
  if (-not $uvPath) { throw 'uv not found — install uv (https://docs.astral.sh/uv/) then re-run with -SkipInstall' }

  Write-Host '== uv tool install windows-mcp'
  & $uvPath tool install --force windows-mcp
  if ($LASTEXITCODE -ne 0) { throw 'uv tool install windows-mcp failed' }
}

if (-not $SkipTasks) {
  Write-Host '== register scheduled tasks (logon, interactive desktop session)'
  $tr1 = 'powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $startPw + '"'
  $tr2 = 'powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $startWin + '"'
  & schtasks /create /tn MinisPlaywrightMCP /tr $tr1 /sc onlogon /it /f
  & schtasks /create /tn MinisWindowsMCP   /tr $tr2 /sc onlogon /it /f

  Write-Host "== firewall: allow $AllowCidr -> TCP $PortPlaywright, $PortWindows"
  & netsh advfirewall firewall delete rule name="MinisPlaywrightMCP" | Out-Null
  & netsh advfirewall firewall delete rule name="MinisWindowsMCP"   | Out-Null
  & netsh advfirewall firewall add rule name="MinisPlaywrightMCP" dir=in action=allow protocol=TCP localport=$PortPlaywright remoteip=$AllowCidr | Out-Null
  & netsh advfirewall firewall add rule name="MinisWindowsMCP"   dir=in action=allow protocol=TCP localport=$PortWindows   remoteip=$AllowCidr | Out-Null

  Write-Host '== run tasks'
  & schtasks /run /tn MinisPlaywrightMCP
  & schtasks /run /tn MinisWindowsMCP
}

Write-Host ''
Write-Host 'Done.'
Write-Host "Playwright MCP : http://${BindHost}:$PortPlaywright/mcp"
Write-Host "Windows-MCP    : http://${BindHost}:$PortWindows/mcp   (Bearer key: %USERPROFILE%\windows-mcp\key.txt)"
