<#
  windows-pc-mcp · make-portable.ps1
  Builds a green/portable folder (+ zip) that needs NO install, NO admin, NO scheduled task:
    pip install --target <out>\vendor <repo>   (deps live in vendor/, nothing touches site-packages)
    <out>\start.ps1  -> sets PYTHONPATH/PATH for vendor (+ pywin32), data/key/profile live inside <out>\data
    <out>\stop.ps1   -> stops server + its Chrome
  Requires only a Python 3.12+ already on the machine (python, python3 or py -3).
  Output default: dist\windows-pc-mcp-<version>-portable\  and  dist\windows-pc-mcp-<version>-portable.zip
#>
param(
  [string]$RepoPath = '',
  [string]$OutDir = '',
  [switch]$NoZip,
  [switch]$NoAuth
)
$ErrorActionPreference = 'Stop'
function Find-Python {
  foreach ($n in @('python', 'python3')) {
    $c = Get-Command $n -ErrorAction SilentlyContinue
    if ($c) { try { & $c.Source -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 2)" 2>$null; if ($LASTEXITCODE -eq 0) { return $c.Source } } catch {} }
  }
  $pl = Get-Command py -ErrorAction SilentlyContinue
  if ($pl) { try { $e = (& $pl.Source -3 -c "import sys; print(sys.executable)" 2>$null | Select-Object -First 1).Trim(); if ($e) { return $e } } catch {} }
  throw 'Python 3.12+ not found'
}
if (-not $RepoPath) { $RepoPath = Split-Path -Parent $PSScriptRoot }
$py = Find-Python
$ver = (Select-String -Path (Join-Path $RepoPath 'src\windows_pc_mcp\__init__.py') -Pattern '__version__\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
if (-not $OutDir) { $OutDir = Join-Path $RepoPath "dist\windows-pc-mcp-$ver-portable" }
if (Test-Path $OutDir) { Remove-Item -Recurse -Force $OutDir }
$scriptsDir = Join-Path $OutDir 'scripts'
$vendor = Join-Path $OutDir 'vendor'
New-Item -ItemType Directory -Force $scriptsDir, $vendor, (Join-Path $OutDir 'data') | Out-Null

"== pip install --target vendor ($RepoPath)"
& $py -m pip install --quiet --upgrade --target $vendor $RepoPath
if ($LASTEXITCODE -ne 0) { throw 'pip --target failed' }
$me = [Security.Principal.WindowsIdentity]::GetCurrent().Name
& icacls $vendor /reset /T /C /Q | Out-Null                    # pip can leave admin-only ACLs (no inherited ACEs) when run elevated
& icacls $vendor /grant:r "${me}:(OI)(CI)F" /T /C /Q | Out-Null
Get-ChildItem -Path $vendor -Recurse -Directory -Filter '__pycache__' -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

Copy-Item (Join-Path $RepoPath 'scripts\start.ps1') $scriptsDir -Force
Copy-Item (Join-Path $RepoPath 'scripts\stop.ps1') $scriptsDir -Force

$launcher = @'
<#
  windows-pc-mcp portable launcher.
  Portable: dependencies in .\vendor, data/key/Chrome profile in .\data; nothing installed.
  Needs only a Python 3.12+ on the machine (python / python3 / py -3).
#>
param(
  [string]$BindHost = '127.0.0.1',
  [int]$Port = 47831,
  [int]$CdpPort = 47822,
  [string]$AllowCidr = '',
  [string]$ChromePath = '',
  [string]$ToolSet = 'all',
  [string]$ExcludeTools = '',
  [switch]$BriefTools,
  [switch]$NoAuth
)
$root = $PSScriptRoot
$vendor = Join-Path $root 'vendor'
$env:PYTHONPATH = "$vendor;$vendor\win32;$vendor\win32\lib;$vendor\pythonwin"
$env:PATH = "$vendor\pywin32_system32;$env:PATH"
$data = Join-Path $root 'data'
$h = @{ BindHost = $BindHost; Port = $Port; CdpPort = $CdpPort; DataDir = $data
        ChromeProfile = (Join-Path $data 'chrome-profile'); KeyFile = (Join-Path $data 'key.txt'); ForcePython = $true }
if ($AllowCidr) { $h.AllowCidr = $AllowCidr }
if ($ChromePath) { $h.ChromePath = $ChromePath }
if ($NoAuth) { $h.NoAuth = $true }
if ($ToolSet) { $h.ToolSet = $ToolSet }
if ($ExcludeTools) { $h.ExcludeTools = $ExcludeTools }
if ($BriefTools) { $h.BriefTools = $true }
& (Join-Path $root 'scripts\start.ps1') @h
'@
$stopLauncher = @'
param([int]$Port = 47831, [int]$CdpPort = 47822, [switch]$KeepChrome)
& (Join-Path $PSScriptRoot 'scripts\stop.ps1') -Port $Port -CdpPort $CdpPort -KeepChrome:$KeepChrome
'@
Set-Content -Path (Join-Path $OutDir 'start.ps1') -Value $launcher -Encoding UTF8
Set-Content -Path (Join-Path $OutDir 'stop.ps1') -Value $stopLauncher -Encoding UTF8
Set-Content -Path (Join-Path $OutDir 'Start.cmd') -Value "@echo off`r`npowershell -NoProfile -ExecutionPolicy Bypass -File `"%~dp0start.ps1`" %*" -Encoding ASCII
Set-Content -Path (Join-Path $OutDir 'Stop.cmd') -Value "@echo off`r`npowershell -NoProfile -ExecutionPolicy Bypass -File `"%~dp0stop.ps1`" %*" -Encoding ASCII

$readme = @"
windows-pc-mcp $ver - portable (green) build

Needs: a Python 3.12+ already installed on the machine (python, python3, or the py launcher).
Does NOT need: pip install, admin rights, a scheduled task, firewall changes.
Everything lives in this folder: dependencies in vendor\, data/key/Chrome profile in data\.
Delete the folder to remove it.

Start:  double-click Start.cmd   (or: powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1)
Stop:   double-click Stop.cmd
Options: start.ps1 -Port 47831 -BindHost 127.0.0.1 [-AllowCidr 192.168.1.0/24] [-ChromePath <chrome.exe>] [-ToolSet all|browser|desktop]
MCP URL: http://127.0.0.1:47831/mcp   (Authorization: Bearer  + data\key.txt; the first start creates it)
Log:    data\server.log    Chrome CDP: 127.0.0.1:47822 (loopback only)
The portable build never registers anything and never changes firewall settings.
"@
Set-Content -Path (Join-Path $OutDir 'README.txt') -Value $readme -Encoding UTF8

if (-not $NoZip) {
  $zip = "$OutDir.zip"
  if (Test-Path $zip) { Remove-Item -Force $zip }
  Compress-Archive -Path $OutDir -DestinationPath $zip
  "portable folder: $OutDir"
  "portable zip   : $zip"
} else { "portable folder: $OutDir" }
