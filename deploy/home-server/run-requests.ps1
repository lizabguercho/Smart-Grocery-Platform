# Runs the refreshes asked for with the Admin page's "Refresh data" button. Every minute (install-tasks.ps1):
# takes the oldest waiting request in grocery.refresh_requests, runs refresh-data.ps1, records how it ended.
# The task never runs twice at once, so while a refresh runs, new presses wait. History: requests.log.
#   powershell -ExecutionPolicy Bypass -File .\run-requests.ps1
$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot
. (Join-Path $PSScriptRoot "common.ps1")
$log = Join-Path $PSScriptRoot "requests.log"
function Log($message) { "$(Get-Date -Format s)  $message" | Tee-Object -FilePath $log -Append }

if ($null -eq (Invoke-GrocerySql "SELECT 1")) { exit 0 }   # Docker or the database is not up (yet)

# A request left "started" by a restart or a crash will never finish: close it
Invoke-GrocerySql ("UPDATE grocery.refresh_requests SET status = 'failed', finished_at = now(), " +
    "note = 'interrupted: the PC restarted or the script was stopped' " +
    "WHERE status = 'started' AND started_at < now() - INTERVAL '5 hours';") | Out-Null

$claimed = Invoke-GrocerySql ("UPDATE grocery.refresh_requests SET status = 'started', started_at = now() " +
    "WHERE request_id = (SELECT MIN(request_id) FROM grocery.refresh_requests WHERE status = 'pending') " +
    "RETURNING request_id;")
$id = if ($claimed) { ($claimed -split "\s+" | Where-Object { $_ -match '^\d+$' } | Select-Object -First 1) } else { $null }
if (-not $id) { exit 0 }

Log "Request #${id} from the Admin page: starting refresh-data.ps1"
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "refresh-data.ps1") *> $null
$code = $LASTEXITCODE
switch ($code) {
    0 { $status = "succeeded"; $note = $null }
    3 { $status = "skipped"; $note = "another refresh was already running (the 05:00 one?)" }
    default { $status = "failed"; $note = "refresh-data.ps1 ended with code ${code}: see refresh.log" }
}
$noteSql = if ($note) { "'" + $note.Replace("'", "''") + "'" } else { "NULL" }
Invoke-GrocerySql ("UPDATE grocery.refresh_requests SET status = '$status', finished_at = now(), " +
    "exit_code = $code, note = $noteSql WHERE request_id = $id;") | Out-Null
Log "Request #${id}: $status$(if ($note) { " ($note)" })"
Publish-HostStatus | Out-Null
if ((Get-Item $log -ErrorAction SilentlyContinue).Length -gt 1MB) { Get-Content $log -Tail 500 | Set-Content $log }
