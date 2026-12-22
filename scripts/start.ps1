<#
Start SafeSiteAI.

  start.bat            light mode: PPE model (ppe-service, port 8012) + console (port 8502), no Docker.
                       Fits an 8 GB laptop. Pages that need the other services (Alertes, Caméras...) say
                       they cannot reach them; the Test PPE page works.
  start.bat docker     full stack with Docker (11 services, console on port 8501). Needs Docker Desktop and
                       about 1.5 GB free; the first time, images are built one at a time.

Stop with stop.bat. Logs and process ids: .run\ (git-ignored).
#>
param([string]$Mode = "light")

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$Run = Join-Path $Root ".run"
New-Item -ItemType Directory -Force $Run | Out-Null

function Wait-Url($url, $seconds) {
    # real time, not loop turns: a request can itself take up to 2 s
    $clock = [Diagnostics.Stopwatch]::StartNew()
    while ($clock.Elapsed.TotalSeconds -lt $seconds) {
        try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 $url | Out-Null; Write-Host ""; return $true }
        catch { Write-Host "." -NoNewline; Start-Sleep 2 }
    }
    Write-Host ""
    return $false
}

if ($Mode -eq "docker") {
    Set-Location $Root
    docker info --format "{{.ServerVersion}}" *> $null
    if ($LASTEXITCODE -ne 0) { Write-Host "Docker ne repond pas : lance Docker Desktop, puis relance start.bat docker." -ForegroundColor Red; exit 1 }
    $images = docker images --format "{{.Repository}}" | Where-Object { $_ -like "safesiteai-*" }
    foreach ($s in (docker compose config --services)) {
        if ($images -notcontains "safesiteai-$s") {
            Write-Host "Construction de l'image $s (une seule fois)..."
            docker compose build $s
            if ($LASTEXITCODE -ne 0) { Write-Host "Echec de la construction de $s." -ForegroundColor Red; exit 1 }
        }
    }
    docker compose up -d
    if ($LASTEXITCODE -ne 0) { exit 1 }
    Write-Host "Attente du dashboard..."
    if (Wait-Url "http://127.0.0.1:8501/_stcore/health" 180) {
        Start-Process "http://localhost:8501"
        Write-Host "SafeSiteAI (Docker) : http://localhost:8501 . Arret : stop.bat" -ForegroundColor Green
    } else { Write-Host "Le dashboard ne repond pas : docker compose logs dashboard" -ForegroundColor Red; exit 1 }
    exit 0
}

# ---------------------------------------------------------------- light mode
$python = (& py -c "import sys; print(sys.executable)").Trim()
& $python -c "import fastapi, uvicorn, multipart, torch, torchvision, streamlit, requests, cv2" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Paquets Python manquants. Installe-les une fois :" -ForegroundColor Red
    Write-Host "  py -m pip install -r services/ppe-service/requirements.txt -r dashboard/requirements.txt"
    exit 1
}
if (-not (Test-Path (Join-Path $Root "services\ppe-service\weights\ppe_fasterrcnn_best.pth"))) {
    Write-Host "Poids absents : services\ppe-service\weights\ppe_fasterrcnn_best.pth (sortie Kaggle, voir docs/ppe-model.md)." -ForegroundColor Red
    exit 1
}
foreach ($port in 8012, 8502) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
        Write-Host "Le port $port est deja utilise : SafeSiteAI tourne deja ? Lance stop.bat d'abord." -ForegroundColor Yellow
        exit 1
    }
}

$env:PYTHONPATH = $Root
$env:PPE_NUM_THREADS = "2"          # less memory; about 7 s per image on a laptop CPU
$ppe = Start-Process $python -ArgumentList "-m", "uvicorn", "main:app", "--port", "8012" -PassThru -WindowStyle Hidden `
    -WorkingDirectory (Join-Path $Root "services\ppe-service") `
    -RedirectStandardOutput "$Run\ppe-service.log" -RedirectStandardError "$Run\ppe-service.err.log"

$env:PPE_SERVICE_URL = "http://127.0.0.1:8012"   # not localhost: ::1 is tried first, uvicorn listens on IPv4
$dash = Start-Process $python -ArgumentList "-m", "streamlit", "run", "app.py", "--server.port", "8502", `
    "--server.headless", "true", "--browser.gatherUsageStats", "false" -PassThru -WindowStyle Hidden `
    -WorkingDirectory (Join-Path $Root "dashboard") `
    -RedirectStandardOutput "$Run\dashboard.log" -RedirectStandardError "$Run\dashboard.err.log"

"$($ppe.Id)`n$($dash.Id)" | Set-Content "$Run\pids.txt"

Write-Host "Chargement du modele PPE (30 s a 3 min selon la memoire libre)" -NoNewline
if (-not (Wait-Url "http://127.0.0.1:8012/health" 300)) {
    Write-Host "ppe-service ne demarre pas : voir .run\ppe-service.err.log" -ForegroundColor Red; exit 1
}
if (-not (Wait-Url "http://127.0.0.1:8502/_stcore/health" 60)) {
    Write-Host "Le dashboard ne demarre pas : voir .run\dashboard.err.log" -ForegroundColor Red; exit 1
}
Start-Process "http://localhost:8502/ppe_test"
Write-Host "SafeSiteAI (leger) : http://localhost:8502/ppe_test . Arret : stop.bat" -ForegroundColor Green
