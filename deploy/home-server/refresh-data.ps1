# Downloads today's files from every chain, loads them, rebuilds the price comparison.
# Run by hand, every day by the scheduled task (install-tasks.ps1), or from the Admin page's "Refresh data"
# button (run-requests.ps1). History: refresh.log.
#   powershell -ExecutionPolicy Bypass -File .\refresh-data.ps1           # everything (about an hour)
#   powershell -ExecutionPolicy Bypass -File .\refresh-data.ps1 -Sample   # a few files per chain (minutes)
# Only one refresh runs at a time: a second one exits with code 3 and loads nothing.
param([switch]$Sample)
$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot
$log = Join-Path $PSScriptRoot "refresh.log"
function Log($message) { "$(Get-Date -Format s)  $message" | Tee-Object -FilePath $log -Append }

# Held open (not shared) for the whole run; Windows releases it when the process ends, even after a crash
$lockPath = Join-Path $PSScriptRoot "refresh.lock"
try { $lock = [System.IO.File]::Open($lockPath, "OpenOrCreate", "ReadWrite", "None") }
catch { Log "Another refresh is already running: this one was skipped."; exit 3 }

$etlArgs = @()
if ($Sample) { $etlArgs += "--sample" }
Log "Refresh started $(if ($Sample) { '(sample)' })"
docker compose --profile tools run --rm etl @etlArgs *>> $log
$code = $LASTEXITCODE
if ($code -eq 0) { Log "Refresh done." } else { Log "Refresh finished with errors (code $code): see above." }
$lock.Close()
if ((Get-Item $log -ErrorAction SilentlyContinue).Length -gt 5MB) { Get-Content $log -Tail 2000 | Set-Content $log }
exit $code
