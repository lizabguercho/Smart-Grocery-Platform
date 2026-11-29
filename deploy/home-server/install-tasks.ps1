# Registers the grocery platform's scheduled tasks (run once, in PowerShell, from this folder):
#   powershell -ExecutionPolicy Bypass -File .\install-tasks.ps1
#   SmartGrocery-Update   at sign-in and every 15 minutes: installs each new version published by CI
#   SmartGrocery-Refresh  every day at 05:00: downloads and loads the chains' new prices (they publish overnight)
#   SmartGrocery-Backup   every day at 03:30: pg_dump to OneDrive (after Ezri's 3am backup)
#   SmartGrocery-Requests every minute: runs the refreshes asked for with the Admin page's "Refresh data" button
# All run "when available": if the PC was off at that time, they run at the next start.
# -MissingOnly registers only the tasks that don't exist yet (update.ps1 uses it after pulling new scripts).
param([string]$BackupDestination = "$env:USERPROFILE\OneDrive\SmartGrocery-backups", [switch]$MissingOnly)

function Task($name, $script, $arguments, $triggers, $limit, $description) {
    if ($MissingOnly -and (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue)) { return }
    $path = Join-Path $PSScriptRoot $script
    $action = New-ScheduledTaskAction -Execute "powershell.exe" `
        -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$path`" $arguments" `
        -WorkingDirectory $PSScriptRoot
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries `
        -ExecutionTimeLimit $limit
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $triggers -Settings $settings `
        -Description $description -Force | Out-Null
    Write-Host "Installed scheduled task '$name'."
}

$every15 = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 15)
Task "SmartGrocery-Update" "update.ps1" "" @((New-ScheduledTaskTrigger -AtLogOn), $every15) `
    (New-TimeSpan -Minutes 10) "Keeps the Smart Grocery Platform up to date"
Task "SmartGrocery-Refresh" "refresh-data.ps1" "" (New-ScheduledTaskTrigger -Daily -At 5am) `
    (New-TimeSpan -Hours 4) "Loads the supermarkets' new prices every day"
Task "SmartGrocery-Backup" "backup.ps1" "-Destination `"$BackupDestination`"" (New-ScheduledTaskTrigger -Daily -At 3:30am) `
    (New-TimeSpan -Hours 1) "Backs up the Smart Grocery database every day"
$everyMinute = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 1)
Task "SmartGrocery-Requests" "run-requests.ps1" "" $everyMinute `
    (New-TimeSpan -Hours 5) "Runs the data refreshes asked for from the Admin page"

if (-not $MissingOnly) { Write-Host "Remove them with: Get-ScheduledTask SmartGrocery-* | Unregister-ScheduledTask -Confirm:`$false" }
