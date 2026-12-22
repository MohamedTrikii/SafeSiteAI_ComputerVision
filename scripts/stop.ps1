<#
Stop SafeSiteAI: the light mode processes (ports 8012 and 8502) and, if it runs, the Docker stack.
Other Docker containers and Docker Desktop itself are left alone.
#>
$Root = Split-Path -Parent $PSScriptRoot
$Run = Join-Path $Root ".run"
$stopped = 0

# light mode: the processes started by start.ps1, then whatever still listens on its ports
if (Test-Path "$Run\pids.txt") {
    foreach ($id in Get-Content "$Run\pids.txt") {
        if ($id -and (Get-Process -Id $id -ErrorAction SilentlyContinue)) {
            Stop-Process -Id $id -Force -ErrorAction SilentlyContinue; $stopped++
        }
    }
    Remove-Item "$Run\pids.txt" -ErrorAction SilentlyContinue
}
foreach ($port in 8012, 8502) {
    Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue |
        ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue; $stopped++ }
}
if ($stopped) { Write-Host "Mode leger arrete (ppe-service, dashboard)." -ForegroundColor Green }

# Docker mode: only this project's containers
docker info --format "{{.ServerVersion}}" *> $null
if ($LASTEXITCODE -eq 0) {
    Set-Location $Root
    if (docker compose ps -q) {
        docker compose down
        Write-Host "Stack Docker arretee." -ForegroundColor Green
        $stopped++
    }
}
if (-not $stopped) { Write-Host "Rien a arreter : SafeSiteAI ne tourne pas." }
