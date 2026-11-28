# Pulls the latest image published by CI and restarts the grocery platform if it changed.
# Run by hand, or every 15 minutes by the scheduled task (install-tasks.ps1). Same safety net as Ezri's:
# after switching, the app must answer /health; if it doesn't, the previous version is put back and the failed
# one is skipped (bad-image.txt) until CI publishes another. History: update.log.
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot
$log = Join-Path $PSScriptRoot "update.log"
$badFile = Join-Path $PSScriptRoot "bad-image.txt"
$image = "ghcr.io/lizabguercho/smart-grocery-platform"
function Log($message) { "$(Get-Date -Format s)  $message" | Tee-Object -FilePath $log -Append }

# Runs a program quietly; returns its output, or $null if it failed. (Windows PowerShell turns a program's
# stderr into a fatal error under "Stop" when output is redirected; expected here, so ignored in this function.)
function Invoke-Quiet([scriptblock]$command) {
    $ErrorActionPreference = "Continue"
    try { $out = & $command 2> $null } catch { return $null }
    if ($LASTEXITCODE -ne 0) { return $null }
    return ($out | Out-String)
}
function Setting($name, $default) {
    $line = Select-String -Path .env -Pattern "^\s*$name\s*=\s*(\S+)" -ErrorAction SilentlyContinue
    if ($line) { return $line.Matches[0].Groups[1].Value } else { return $default }
}
$tag = Setting "IMAGE_TAG" "latest"
$port = Setting "PORT" "8200"

function ImageId($ref) {
    $id = Invoke-Quiet { docker image inspect --format "{{.Id}}" $ref }
    if ($id) { return $id.Trim() } else { return "" }
}
function RunningImage {
    $container = Invoke-Quiet { docker compose ps -q app }
    if (-not $container) { return "" }
    $id = Invoke-Quiet { docker inspect --format "{{.Image}}" (($container.Trim() -split "\s+")[0]) }
    if ($id) { return $id.Trim() } else { return "" }
}
function Describe($ref) {
    if (-not $ref) { return "nothing" }
    $commit, $message = "", ""
    $envJson = Invoke-Quiet { docker image inspect --format "{{json .Config.Env}}" $ref }
    if ($envJson) {
        foreach ($line in ($envJson | ConvertFrom-Json)) {
            if ($line -like "GROCERY_COMMIT=*") { $commit = $line.Substring(15) }
            elseif ($line -like "GROCERY_COMMIT_MESSAGE=*") { $message = $line.Substring(23) }
        }
    }
    if (-not $commit) { return ($ref -replace "^sha256:", "").Substring(0, 12) }
    if ($message) { return "$commit ($message)" } else { return $commit }
}
function Healthy {
    foreach ($i in 1..40) {
        try { return ((Invoke-RestMethod -Uri "http://127.0.0.1:$port/health" -TimeoutSec 5).status -eq "ok") }
        catch { Start-Sleep -Seconds 3 }
    }
    return $false
}

try {
    if ($null -eq (Invoke-Quiet { docker info })) { Log "Docker is not running yet; skipping (Ezri's update task restarts it)."; exit 0 }
    $current = RunningImage
    docker compose pull app db --quiet
    $latest = ImageId "${image}:${tag}"
    if (-not $latest) { Log "No image ${image}:${tag} after the pull (offline? IMAGE_TAG in .env?)."; exit 1 }
    $bad = if (Test-Path $badFile) { (Get-Content $badFile -Raw).Trim() } else { "" }

    if ($latest -eq $bad) {
        if (-not $current -and (ImageId "${image}:previous")) { $env:IMAGE_TAG = "previous"; docker compose up -d --remove-orphans }
        exit 0
    }
    if ($latest -eq $current) { docker compose up -d --remove-orphans; exit 0 }   # nothing new; starts it if stopped

    if ($current) { docker tag $current "${image}:previous" }
    docker compose up -d --remove-orphans
    if (Healthy) {
        Log "Updated: $(Describe $current) -> $(Describe $latest)"
        Remove-Item $badFile -ErrorAction SilentlyContinue
        docker image prune -f *> $null
    } elseif (-not $current) {
        Log "The app does not pass its health check and there is no previous version. See: docker compose logs --tail 50"
        exit 1
    } else {
        Log "The new version $(Describe $latest) failed its health check: going back to the previous one (failed-update.log)."
        Invoke-Quiet { docker compose logs app migrate --tail 300 } | Set-Content -Path (Join-Path $PSScriptRoot "failed-update.log")
        $env:IMAGE_TAG = "previous"
        docker compose up -d --remove-orphans
        if (Healthy) {
            Set-Content -Path $badFile -Value $latest
            Log "Rolled back: $(Describe $latest) -> $(Describe $current)."
        } else {
            Remove-Item Env:IMAGE_TAG
            docker compose up -d --remove-orphans
            Log "The previous version fails too, so the new one was kept. See: docker compose logs --tail 50"
        }
        exit 1
    }
    if ((Get-Item $log -ErrorAction SilentlyContinue).Length -gt 1MB) { Get-Content $log -Tail 500 | Set-Content $log }
} catch {
    Log "Update failed: $_"
    exit 1
}
