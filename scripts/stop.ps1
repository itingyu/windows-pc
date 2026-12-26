<#
  windows-pc-mcp · stop.ps1
  Stops what start.ps1 started:
    - the unified MCP server listening on <Port>
    - the Playwright Chrome launched on the loopback CDP port <CdpPort> (skip with -KeepChrome)
  Only touches your own processes listening on those ports; no admin required.
#>
param(
  [int]$Port = 47831,
  [int]$CdpPort = 47822,
  [switch]$KeepChrome
)
$ErrorActionPreference = 'Continue'
function Get-ListenerPids([int]$p) {
  try {
    $conns = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue
    if ($conns) { return @($conns | Select-Object -ExpandProperty OwningProcess -Unique) }
  } catch {}
  try {
    $lines = & netstat.exe -ano -p tcp 2>$null | Select-String -Pattern "LISTENING" | Where-Object { $_ -match "[:.]$p\s" }
    $pids = @()
    foreach ($l in $lines) { if ("$l" -match '(\d+)\s*$') { $pids += [int]$Matches[1] } }
    return @($pids | Sort-Object -Unique)
  } catch {}
  return @()
}
function Stop-OnPort([int]$p, [string]$what) {
  $pids = @(Get-ListenerPids $p | Where-Object { $_ -gt 0 -and $_ -ne $PID })
  if (-not $pids) { "== ${what}: nothing listening on $p"; return }
  foreach ($procId in $pids) {
    $name = (Get-Process -Id $procId -ErrorAction SilentlyContinue).ProcessName
    try {
      Stop-Process -Id $procId -Force -ErrorAction Stop
      "stopped ${what}: pid=$procId ($name) on port $p"
    } catch {
      "could not stop pid=$procId ($name) on port ${p}: $($_.Exception.Message)"
    }
  }
}
Stop-OnPort $Port 'windows-pc-mcp server'
if ($KeepChrome) { "== kept Chrome on CDP $CdpPort (-KeepChrome)" }
else { Stop-OnPort $CdpPort 'Chrome (CDP)' }
