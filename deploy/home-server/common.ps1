# Shared by update.ps1 and run-requests.ps1 (dot-sourced): talking to the database through psql in the db
# container, and reporting the PC's state to the Admin page.

# Runs SQL as the owner through psql in the db container. Returns psql's output (trimmed), or $null if it failed
# (database down, table not created yet by an older image, ...). Never throws.
function Invoke-GrocerySql([string]$sql) {
    $ErrorActionPreference = "Continue"
    # Windows PowerShell 5 sends ASCII to programs by default: Hebrew in a log line would arrive as '?'
    $OutputEncoding = New-Object System.Text.UTF8Encoding $false
    try { [Console]::OutputEncoding = $OutputEncoding } catch { }   # no console when run hidden: nothing to set
    try {
        $out = $sql | docker compose exec -T db psql -U grocery -d grocery -X -q -t -A -v ON_ERROR_STOP=1 2> $null
    } catch { return $null }
    if ($LASTEXITCODE -ne 0) { return $null }
    return ($out | Out-String).Trim()
}

function ConvertTo-IsoTime($value) {
    # Task Scheduler reports "never" as a date in 1999, and no next run as nothing
    if ($null -eq $value -or $value.Year -lt 2000) { return $null }
    return ([DateTimeOffset]$value).ToString("o")
}

function Get-LastLogLine([string]$name) {
    $path = Join-Path $PSScriptRoot $name
    if (-not (Test-Path $path)) { return $null }
    # The scripts' own lines start with a timestamp; refresh.log also holds the ETL's output
    $line = Get-Content $path -Tail 400 -ErrorAction SilentlyContinue |
        Where-Object { $_ -match '^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d' } | Select-Object -Last 1
    return $line
}

# Writes the scheduled tasks (next and last runs, last result), the last line of each log, the disk and the
# scripts' commit to grocery.host_status, which the Admin page shows. The app runs in a container and cannot
# see any of this itself.
function Publish-HostStatus([hashtable]$extra = @{}) {
    $tasks = @(Get-ScheduledTask -TaskName "SmartGrocery-*" -ErrorAction SilentlyContinue | ForEach-Object {
        $info = $_ | Get-ScheduledTaskInfo -ErrorAction SilentlyContinue
        [ordered]@{
            name        = $_.TaskName
            state       = "$($_.State)"
            last_run    = ConvertTo-IsoTime $info.LastRunTime
            last_result = $info.LastTaskResult
            next_run    = ConvertTo-IsoTime $info.NextRunTime
            missed_runs = $info.NumberOfMissedRuns
        }
    })
    $logs = [ordered]@{}
    foreach ($name in "update.log", "refresh.log", "backup.log", "requests.log") { $logs[$name] = Get-LastLogLine $name }
    $disk = Get-PSDrive -Name ((Get-Item $PSScriptRoot).PSDrive.Name) -ErrorAction SilentlyContinue
    $root = Join-Path $PSScriptRoot "..\.."
    $commit = $null
    if (Get-Command git -ErrorAction SilentlyContinue) {
        $ErrorActionPreference = "Continue"
        $commit = (git -C $root log -1 --format="%h %s" 2> $null | Out-String).Trim()
    }
    $payload = [ordered]@{
        computer       = $env:COMPUTERNAME
        reported_at    = (Get-Date).ToString("o")
        tasks          = $tasks
        logs           = $logs
        disk_free_gb   = if ($disk) { [math]::Round($disk.Free / 1GB, 1) } else { $null }
        disk_used_gb   = if ($disk) { [math]::Round($disk.Used / 1GB, 1) } else { $null }
        scripts_commit = $commit
    }
    foreach ($key in $extra.Keys) { $payload[$key] = $extra[$key] }
    $json = $payload | ConvertTo-Json -Depth 5 -Compress
    # Dollar-quoted, so nothing in the JSON needs escaping
    $sql = 'INSERT INTO grocery.host_status (name, payload, reported_at) VALUES (''pc'', $hs$' + $json + '$hs$::jsonb, now()) ' +
        'ON CONFLICT (name) DO UPDATE SET payload = EXCLUDED.payload, reported_at = EXCLUDED.reported_at;'
    return ($null -ne (Invoke-GrocerySql $sql))
}
