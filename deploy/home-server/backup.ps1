# Backs up the grocery database (pg_dump, compressed custom format) to a synced folder, OneDrive by default.
# Keeps the 14 most recent. The downloaded chain files are not backed up: the ETL downloads them again.
# History: backup.log.
#
# Restore the newest dump (replaces the current data):
#   docker compose stop app
#   Get-Content <dump> -AsByteStream -Raw | docker compose exec -T db pg_restore -U grocery -d grocery --clean --if-exists
#   (Windows PowerShell 5: docker compose cp <dump> db:/tmp/r.dump; docker compose exec db pg_restore -U grocery -d grocery --clean --if-exists /tmp/r.dump)
#   docker compose start app
param([string]$Destination = "$env:USERPROFILE\OneDrive\SmartGrocery-backups", [int]$Keep = 14)
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot
$log = Join-Path $PSScriptRoot "backup.log"
function Log($message) { "$(Get-Date -Format s)  $message" | Tee-Object -FilePath $log -Append }

try {
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    $name = "grocery-{0}.dump" -f (Get-Date -Format "yyyy-MM-dd_HHmm")
    # Dump inside the container, then copy out: piping binary through PowerShell 5 would corrupt it
    docker compose exec -T db pg_dump -U grocery -d grocery --format=custom --file=/tmp/backup.dump
    if ($LASTEXITCODE -ne 0) { throw "pg_dump failed (code $LASTEXITCODE)" }
    docker compose cp db:/tmp/backup.dump (Join-Path $Destination $name)
    if ($LASTEXITCODE -ne 0) { throw "copying the dump out of the container failed (code $LASTEXITCODE)" }
    docker compose exec -T db rm -f /tmp/backup.dump
    Get-ChildItem $Destination -Filter "grocery-*.dump" | Sort-Object Name -Descending | Select-Object -Skip $Keep | Remove-Item
    $size = "{0:N1} MB" -f ((Get-Item (Join-Path $Destination $name)).Length / 1MB)
    Log "Backup done: $name ($size) in $Destination"
} catch {
    Log "Backup FAILED: $_"
    exit 1
}
if ((Get-Item $log -ErrorAction SilentlyContinue).Length -gt 1MB) { Get-Content $log -Tail 500 | Set-Content $log }
