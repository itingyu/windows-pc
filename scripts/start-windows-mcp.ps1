# windows-pc · start Windows-MCP
# Serves Windows-MCP (desktop / native apps) over Streamable HTTP with a bearer key.
# Default: http://100.64.0.4:8933/mcp  (Authorization: Bearer <key.txt>)
# Run from a scheduled task that is created with /it (interactive desktop session).
param(
  [string]$BindHost = '100.64.0.4',
  [int]$Port = 8933,
  [string]$Allowlist = '100.64.0.0/10',
  [string]$DataDir = (Join-Path $env:USERPROFILE 'windows-mcp')
)

$ErrorActionPreference = 'Continue'
New-Item -ItemType Directory -Force $DataDir | Out-Null
$log = Join-Path $DataDir 'server.log'
function Log($m) { "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] $m" | Out-File -Append -Encoding utf8 $log }

# locate windows-mcp.exe (uv tool install puts it in ~\.local\bin)
$exe = $null
$cands = @(
  (Join-Path $env:USERPROFILE '.local\bin\windows-mcp.exe'),
  (Get-Command windows-mcp -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
)
foreach ($c in $cands) { if ($c -and (Test-Path $c)) { $exe = $c; break } }
if (-not $exe) { throw 'windows-mcp not installed — run: uv tool install windows-mcp' }

# bearer key: generated on first run, kept next to the log
$keyFile = Join-Path $DataDir 'key.txt'
if (-not (Test-Path $keyFile)) {
  $bytes = New-Object byte[] 16
  [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  $hex = ($bytes | ForEach-Object { $_.ToString('x2') }) -join ''
  Set-Content -Path $keyFile -Value $hex -Encoding ASCII
}
$key = (Get-Content $keyFile -Raw).Trim()

Log "starting windows-mcp on ${BindHost}:$Port"
& $exe serve --transport streamable-http --host $BindHost --port $Port --ip-allowlist $Allowlist --auth-key $key *>> $log
