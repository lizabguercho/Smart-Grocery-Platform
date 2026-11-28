# Downloads today's files from Shufersal, Rami Levy and Victory, loads them, rebuilds the price comparison.
# Run by hand, or every day by the scheduled task (install-tasks.ps1). History: refresh.log.
#   powershell -ExecutionPolicy Bypass -File .\refresh-data.ps1           # everything (about an hour)
#   powershell -ExecutionPolicy Bypass -File .\refresh-data.ps1 -Sample   # a few files per chain (minutes)
param([switch]$Sample)
$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot
$log = Join-Path $PSScriptRoot "refresh.log"
function Log($message) { "$(Get-Date -Format s)  $message" | Tee-Object -FilePath $log -Append }

$etlArgs = @()
if ($Sample) { $etlArgs += "--sample" }
Log "Refresh started $(if ($Sample) { '(sample)' })"
docker compose --profile tools run --rm etl @etlArgs *>> $log
if ($LASTEXITCODE -eq 0) { Log "Refresh done." } else { Log "Refresh finished with errors (code $LASTEXITCODE): see above." }
if ((Get-Item $log -ErrorAction SilentlyContinue).Length -gt 5MB) { Get-Content $log -Tail 2000 | Set-Content $log }
exit $LASTEXITCODE
