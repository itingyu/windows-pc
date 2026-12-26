<#
  windows-pc-mcp · install.ps1
  - installs this repo with pip (default; console script windows-pc-mcp) or optionally as a uv tool (-UseUv)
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
  [switch]$UseUv,
  [switch]$SkipInstall,
  [switch]$SkipTasks
)
$ErrorActionPreference = 'Stop'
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
if (-not $RepoPath) { $RepoPath = Split-Path -Parent $PSScriptRoot }
$startScript = Join-Path $RepoPath 'scripts\start.ps1'
if (-not (Test-Path $startScript)) { throw "start.ps1 not found: $startScript" }

if (-not $SkipInstall) {
  $pyExe = Find-Python
  if (-not $pyExe) { throw 'Python 3.12+ not found (tried python, python3, py -3). Install it from python.org or your package manager, then re-run.' }

  if ($UseUv) {
    $uvPath = $null
    $uvCmd = Get-Command uv -ErrorAction SilentlyContinue
    if ($uvCmd) { $uvPath = $uvCmd.Source }
    if (-not $uvPath) {
      $direct = Join-Path (Split-Path $pyExe) 'Scripts\uv.exe'
      if (Test-Path $direct) { $uvPath = $direct }
    }
    if (-not $uvPath) {
      "== pip install uv (because -UseUv was given)"
      & $pyExe -m pip install --quiet -U uv
      $cands = @((Join-Path (Split-Path $pyExe) 'Scripts\uv.exe'))
      $cands += @(Get-ChildItem "$env:APPDATA\Python\*\Scripts\uv.exe" -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
      $uvPath = ($cands | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1)
    }
    if (-not $uvPath) { throw 'uv not found. Install uv or omit -UseUv to use pip.' }
    "== uv tool install $RepoPath"
    & $uvPath tool install --force $RepoPath
    if ($LASTEXITCODE -ne 0) { throw 'uv tool install failed' }
  } else {
    "== pip install $RepoPath  (python: $pyExe)"
    & $pyExe -m pip install --quiet --upgrade $RepoPath
    if ($LASTEXITCODE -ne 0) { throw 'pip install failed' }
  }
}

if (-not $SkipTasks) {
  "== scheduled task $TaskName (at logon, interactive session)"
  $exePath = ''
  if (-not $UseUv) {
    try {
      $sd = & $pyExe -c "import sysconfig; print(sysconfig.get_path('scripts'))" 2>$null | Select-Object -First 1
      $cand = Join-Path ("$sd".Trim()) 'windows-pc-mcp.exe'
      if (Test-Path $cand) { $exePath = $cand }
    } catch {}
  }
  $taskArgs = '-BindHost ' + $BindHost + ' -Port ' + $Port
  if ($exePath) { $taskArgs += ' -ExePath "' + $exePath + '"' }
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
