<#
  windows-pc-mcp · uninstall.ps1
  Reverses install.ps1. Everything is best-effort and non-fatal; no admin needed except
  removing a firewall rule or a machine-wide task created by an elevated shell.
  1) stops server + Chrome (via stop.ps1 unless -SkipStop)
  2) removes the optional logon task (<TaskName>, if present)
  3) removes the optional firewall rule named <TaskName> (if present / permitted)
  4) uninstalls the package (pip or uv)
  5) -PurgeData also deletes key/log/Chrome profile/screenshot cache
#>
param(
  [string]$TaskName = 'WindowsPCMCP',
  [int]$Port = 47831,
  [int]$CdpPort = 47822,
  [switch]$UseUv,
  [switch]$SkipStop,
  [switch]$KeepChrome,
  [switch]$PurgeData
)
$ErrorActionPreference = 'Continue'
$RepoScripts = $PSScriptRoot
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
function Find-Python {
  foreach ($n in @('python', 'python3')) {
    $c = Get-Command $n -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
  }
  $pl = Get-Command py -ErrorAction SilentlyContinue
  if ($pl) { try { return (& $pl.Source -3 -c "import sys; print(sys.executable)" 2>$null | Select-Object -First 1).Trim() } catch {} }
  return $null
}

"== 1/5 stop"
if (-not $SkipStop) {
  & (Join-Path $RepoScripts 'stop.ps1') -Port $Port -CdpPort $CdpPort -KeepChrome:$KeepChrome
}

"== 2/5 optional logon task: $TaskName"
schtasks /query /tn $TaskName *> $null
if ($LASTEXITCODE -eq 0) {
  schtasks /end /tn $TaskName *> $null
  schtasks /delete /tn $TaskName /f *> $null
  if ($LASTEXITCODE -eq 0) { "removed task $TaskName" } else { "WARN: could not delete task $TaskName (non-admin?)" }
} else { "no task $TaskName" }

"== 3/5 optional firewall rule: $TaskName"
$fw = netsh advfirewall firewall show rule name=$TaskName 2>&1 | Out-String
if ($fw -notmatch 'No rules match|没有与指定标准相匹配的规则') {
  netsh advfirewall firewall delete rule name=$TaskName *> $null
  if ($LASTEXITCODE -eq 0) { "removed firewall rule $TaskName" } else { "WARN: could not remove firewall rule $TaskName (needs an elevated shell)" }
} else { "no firewall rule $TaskName" }

"== 4/5 uninstall package"
if ($UseUv) {
  $uv = Get-Command uv -ErrorAction SilentlyContinue
  if ($uv) { & $uv.Source tool uninstall windows-pc-mcp } else { "uv not found; skipped" }
} else {
  $pyExe = Find-Python
  if ($pyExe) {
    & $pyExe -m pip uninstall -y windows-pc-mcp
    if ($LASTEXITCODE -ne 0) { "WARN: pip uninstall failed (package may be installed elsewhere; also try: python -m pip uninstall -y windows-pc-mcp)" }
  } else { "python not found; skipped pip uninstall" }
}

"== 5/5 data"
$dataDirs = @()
if ($PurgeData) {
  $dataDirs += (Join-Path $env:USERPROFILE 'windows-pc')
  $dataDirs += (Join-Path $env:LOCALAPPDATA 'windows-pc-mcp')
  $dataDirs += (Join-Path $env:TEMP 'windows-pc-mcp-shots')
  foreach ($d in $dataDirs) {
    if (Test-Path $d) { Remove-Item -Recurse -Force $d -ErrorAction SilentlyContinue; "purged $d" }
  }
} else {
  "kept %USERPROFILE%\windows-pc, %LOCALAPPDATA%\windows-pc-mcp, %TEMP%\windows-pc-mcp-shots (pass -PurgeData to delete)"
}
""
"Done."
