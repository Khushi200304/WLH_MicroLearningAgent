# Start WLH_ADMIN backend + frontend (run from WLH_ADMIN folder)
# Stop WLH_microlearning_frontend if ports 8000/5173 are already in use.

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot

if (-not (Test-Path "$Root\venv\Scripts\Activate.ps1")) {
    Write-Host "Creating Python venv..."
    python -m venv "$Root\venv"
}

Write-Host "Installing Python dependencies..."
& "$Root\venv\Scripts\python.exe" -m pip install -q -r "$Root\requirements.txt"

if (-not (Test-Path "$Root\frontend\node_modules")) {
    Write-Host "Installing frontend dependencies..."
    Push-Location "$Root\frontend"
    npm install
    Pop-Location
}

New-Item -ItemType Directory -Force -Path "$Root\docs", "$Root\uploads", "$Root\output" | Out-Null

Write-Host ""
Write-Host "Starting backend on http://127.0.0.1:8000 ..."
Start-Process powershell -ArgumentList @(
    "-NoExit", "-Command",
    "Set-Location '$Root\src'; & '$Root\venv\Scripts\Activate.ps1'; uvicorn api.main:app --reload --host 127.0.0.1 --port 8000"
)

Start-Sleep -Seconds 2

Write-Host "Starting frontend on http://localhost:5173 ..."
Start-Process powershell -ArgumentList @(
    "-NoExit", "-Command",
    "Set-Location '$Root\frontend'; npm run dev"
)

Write-Host ""
Write-Host "WLH_ADMIN is starting."
Write-Host "  App:     http://localhost:5173"
Write-Host "  API:     http://127.0.0.1:8000/docs"
Write-Host "  Login:   admin / wlh2024"
Write-Host ""
Write-Host "Upload DOCX transcripts at Admin -> Upload, then run the pipeline."
