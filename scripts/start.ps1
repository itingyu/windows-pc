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
  [int]$Port = 47831,
  [int]$CdpPort = 47822,
  [string]$ChromeProfile = (Join-Path $env:LOCALAPPDATA 'windows-pc-mcp\chrome-profile'),
  [string]$DataDir = (Join-Path $env:USERPROFILE 'windows-pc'),
  [string]$ChromePath = '',
  [string]$ExePath = '',
  [string]$KeyFile = '',
  [string]$ToolSet = 'all',        # all | browser | desktop
  [string]$ExcludeTools = '',      # comma separated tool names to leave out
  [switch]$BriefTools,             # shorten tool descriptions (fewer tokens)
  [switch]$NoAuth,                 # disable HTTP auth (open endpoint; loopback or trusted network only)
  [switch]$ForcePython             # ignore any installed console exe, run `python -m windows_pc_mcp`
)
$ErrorActionPreference = 'Continue'
function Test-PythonExe([string]$exe) {
  if (-not $exe -or -not (Test-Path $exe)) { return $false }
  try { & $exe -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 2)" 2>$null; return ($LASTEXITCODE -eq 0) } catch { return $false }
}
function Find-Python {
  # Any Python 3.12+ works (python.org, Store, Anaconda, ...); also tries the Windows py launcher.
  foreach ($n in @('python','python3')) {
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
if ($ExePath -and (Test-Path $ExePath)) { $exe = $ExePath }
if ($ForcePython) { $exe = $null }
if (-not $exe -and -not $ForcePython) {
  foreach ($c in @((Join-Path $env:USERPROFILE '.local\bin\windows-pc-mcp.exe'), (Get-Command windows-pc-mcp -ErrorAction SilentlyContinue | ForEach-Object { $_.Source }))) {
    if ($c -and (Test-Path $c)) { $exe = $c; break }
  }
}
$pyExe = $null
if (-not $exe) {
  # pip-installed console script sitting next to the Python interpreter, else `python -m windows_pc_mcp`
  $pyExe = Find-Python
  if ($pyExe) {
    if (-not $ForcePython) {
    try {
      $sd = & $pyExe -c "import sysconfig; print(sysconfig.get_path('scripts'))" 2>$null | Select-Object -First 1
      $cand = Join-Path ("$sd".Trim()) 'windows-pc-mcp.exe'
      if (Test-Path $cand) { $exe = $cand }
    } catch {}
    }
    if (-not $exe) {
      & $pyExe -c "import windows_pc_mcp" 2>$null
      if ($LASTEXITCODE -ne 0) {
        Log 'windows-pc-mcp not found - run scripts\install.ps1'
        throw 'windows-pc-mcp not installed; run scripts\install.ps1'
      }
    }
  } else {
    Log 'windows-pc-mcp not found - run scripts\install.ps1'
    throw 'windows-pc-mcp not installed; run scripts\install.ps1'
  }
}

if (-not $KeyFile) { $KeyFile = Join-Path $DataDir 'key.txt' }
if (-not $NoAuth -and -not (Test-Path $KeyFile)) {
  $bytes = New-Object byte[] 16
  [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  $hex = ($bytes | ForEach-Object { $_.ToString('x2') }) -join ''
  Set-Content -Path $KeyFile -Value $hex -Encoding ASCII
  Log "created auth key file: $KeyFile"
}
$key = if ($NoAuth) { '' } else { (Get-Content $KeyFile -Raw).Trim() }

$srvArgs = @('serve', '--host', $BindHost, '--port', "$Port",
             '--cdp-url', "http://127.0.0.1:$CdpPort", '--chrome-profile', $ChromeProfile)
if ($AllowCidr) { $srvArgs += @('--ip-allowlist', $AllowCidr) }
if ($ChromePath) { $srvArgs += @('--chrome-path', $ChromePath) }
if ($ToolSet) { $srvArgs += @('--tools', $ToolSet) }
if ($ExcludeTools) { $srvArgs += @('--exclude-tools', $ExcludeTools) }
if ($BriefTools) { $srvArgs += '--brief-tools' }
if ($NoAuth) { $srvArgs += '--no-auth' } else { $srvArgs += @('--auth-key-file', $KeyFile) }
if ($exe) {
  Log "using $exe"
  & $exe @srvArgs *>> $log
} else {
  Log "using $pyExe -m windows_pc_mcp"
  & $pyExe -m windows_pc_mcp @srvArgs *>> $log
}
