<#
  windows-pc-mcp · start.ps1
  1) ensure Chrome is running in this desktop session with CDP on 127.0.0.1:<CdpPort>
  2) start the unified MCP server (desktop 20 + browser 26 tools) on <BindHost>:<Port>
  Used by the scheduled task (run at logon, interactive session) or manually:
    powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1
#>
param(
  [string]$BindHost = '127.0.0.1',
  [string]$AllowCidr = '',
  [int]$Port = 8931,
  [int]$CdpPort = 9222,
  [string]$ChromeProfile = (Join-Path $env:LOCALAPPDATA 'windows-pc-mcp\chrome-profile'),
  [string]$DataDir = (Join-Path $env:USERPROFILE 'windows-pc'),
  [string]$ChromePath = '',
  [string]$KeyFile = '',
  [string]$ToolSet = 'all',        # all | browser | desktop
  [string]$ExcludeTools = '',      # comma separated tool names to leave out
  [switch]$BriefTools              # shorten tool descriptions (fewer tokens)
)
$ErrorActionPreference = 'Continue'
New-Item -ItemType Directory -Force $DataDir, $ChromeProfile | Out-Null
$log = Join-Path $DataDir 'server.log'
function Log($m) { "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] $m" | Out-File -Append -Encoding utf8 $log }

# --- 1. Chrome with CDP (loopback only) -------------------------------------
if (-not $ChromePath) {
  foreach ($p in @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe", "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe")) {
    if (Test-Path $p) { $ChromePath = $p; break }
  }
}
$cdpUp = $false
try { $r = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$CdpPort/json/version" -TimeoutSec 2; $cdpUp = ($r.StatusCode -eq 200) } catch {}
if (-not $cdpUp -and $ChromePath) {
  Log "launching chrome: $ChromePath (CDP $CdpPort, profile $ChromeProfile)"
  Start-Process -FilePath $ChromePath -ArgumentList @("--remote-debugging-port=$CdpPort", "--user-data-dir=$ChromeProfile", '--no-first-run', '--no-default-browser-check')
  for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 500
    try { $r = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$CdpPort/json/version" -TimeoutSec 2; $cdpUp = ($r.StatusCode -eq 200); if ($cdpUp) { break } } catch {}
  }
}
Log "cdp up=$cdpUp; starting windows-pc-mcp on ${BindHost}:$Port"

# --- 2. unified MCP server ---------------------------------------------------
$exe = $null
foreach ($c in @((Join-Path $env:USERPROFILE '.local\bin\windows-pc-mcp.exe'), (Get-Command windows-pc-mcp -ErrorAction SilentlyContinue | ForEach-Object { $_.Source }))) {
  if ($c -and (Test-Path $c)) { $exe = $c; break }
}
if (-not $exe) { Log 'windows-pc-mcp.exe not found - run scripts\install.ps1'; throw 'windows-pc-mcp not installed; run scripts\install.ps1' }

if (-not $KeyFile) { $KeyFile = Join-Path $DataDir 'key.txt' }
if (-not (Test-Path $KeyFile)) {
  $bytes = New-Object byte[] 16
  [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  $hex = ($bytes | ForEach-Object { $_.ToString('x2') }) -join ''
  Set-Content -Path $KeyFile -Value $hex -Encoding ASCII
  Log "created auth key file: $KeyFile"
}
$key = (Get-Content $KeyFile -Raw).Trim()

$srvArgs = @('serve', '--host', $BindHost, '--port', "$Port", '--auth-key-file', $KeyFile,
             '--cdp-url', "http://127.0.0.1:$CdpPort", '--chrome-profile', $ChromeProfile)
if ($AllowCidr) { $srvArgs += @('--ip-allowlist', $AllowCidr) }
if ($ChromePath) { $srvArgs += @('--chrome-path', $ChromePath) }
if ($ToolSet) { $srvArgs += @('--tools', $ToolSet) }
if ($ExcludeTools) { $srvArgs += @('--exclude-tools', $ExcludeTools) }
if ($BriefTools) { $srvArgs += '--brief-tools' }
& $exe @srvArgs *>> $log
