#!/usr/bin/env pwsh
# =====================================================================
# Leviathon Setup Pack — Windows (PowerShell)
# Run this on a fresh machine to install and launch Leviathon Studio.
#
# Usage (PowerShell, as Administrator if Python/ffmpeg need installing):
#   Set-ExecutionPolicy RemoteSigned -Scope CurrentUser -Force
#   .\leviathon\setup.ps1
#
# What it does:
#   1. Checks Python 3.10+ and ffmpeg
#   2. Creates a venv (.venv) and installs requirements
#   3. Copies .env.example to .env (you fill in your API keys)
#   4. Downloads the English speech model (optional)
#   5. Starts Leviathon: python -m leviathon
# =====================================================================
$ErrorActionPreference = "Stop"

$ROOT = Resolve-Path "$PSScriptRoot\.."
$LEVIATHON_DIR = Join-Path $ROOT "leviathon"
$VENV_DIR = Join-Path $ROOT ".venv"
$REQUIREMENTS = Join-Path $ROOT "requirements.txt"
$ENV_EXAMPLE = Join-Path $LEVIATHON_DIR ".env.example"
$ENV_FILE = Join-Path $ROOT ".env"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Leviathon Studio — Setup Pack" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# ---------------------------------------------------------------- 1. Python
Write-Host "[1/6] Checking Python…" -ForegroundColor Yellow
$python = if (Get-Command python -ErrorAction SilentlyContinue) { "python" }
          elseif (Get-Command py -ErrorAction SilentlyContinue) { "py" }
          else { $null }

if (-not $python) {
    Write-Host "Python not found on PATH. Install Python 3.10+ from https://python.org" -ForegroundColor Red
    exit 1
}
$pyver = & $python --version 2>&1
Write-Host "  Found: $pyver" -ForegroundColor Green

# ---------------------------------------------------------------- 2. ffmpeg
Write-Host "[2/6] Checking ffmpeg…" -ForegroundColor Yellow
$ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
if (-not $ffmpeg) {
    Write-Host "ffmpeg not found on PATH." -ForegroundColor Red
    Write-Host "  Install it: https://ffmpeg.org/download.html" -ForegroundColor Red
    Write-Host "  Or: winget install ffmpeg" -ForegroundColor Gray
    exit 1
}
Write-Host "  Found: $($ffmpeg.Source)" -ForegroundColor Green

# ---------------------------------------------------------------- 3. venv + requirements
Write-Host "[3/6] Creating virtual environment and installing requirements…" -ForegroundColor Yellow
if (-not (Test-Path $VENV_DIR)) {
    & $python -m venv $VENV_DIR
    Write-Host "  venv created at $VENV_DIR" -ForegroundColor Green
}
$venv_python = Join-Path $VENV_DIR "Scripts\python.exe"
if (-not (Test-Path $venv_python)) {
    $venv_python = Join-Path $VENV_DIR "bin\python.exe"
}

# Upgrade pip
& $venv_python -m pip install --upgrade pip > $null 2>&1

# Install requirements
if (Test-Path $REQUIREMENTS) {
    Write-Host "  Installing Python packages (this may take a few minutes)…" -ForegroundColor Gray
    & $venv_python -m pip install -r $REQUIREMENTS
    Write-Host "  Requirements installed." -ForegroundColor Green
} else {
    Write-Host "  requirements.txt not found — skipping package install." -ForegroundColor Red
}

# ---------------------------------------------------------------- 4. .env
Write-Host "[4/6] Setting up .env…" -ForegroundColor Yellow
if (-not (Test-Path $ENV_FILE)) {
    if (Test-Path $ENV_EXAMPLE) {
        Copy-Item $ENV_EXAMPLE $ENV_FILE
        Write-Host "  Copied .env.example → .env" -ForegroundColor Green
        Write-Host "  IMPORTANT: Edit .env and add your API keys (PEAKCUT_AI_KEY, etc.)" -ForegroundColor Yellow
    } else {
        Write-Host "  .env.example not found — creating empty .env" -ForegroundColor Red
        "" | Out-File $ENV_FILE -Encoding utf8
    }
} else {
    Write-Host "  .env already exists — leaving it unchanged." -ForegroundColor Gray
}

# ---------------------------------------------------------------- 5. Speech model (optional)
Write-Host "[5/6] Downloading English speech model (optional, ~480 MB)…" -ForegroundColor Yellow
Write-Host "  This is used for captions/alignment. You can skip and download later." -ForegroundColor Gray
$modelDownload = Read-Host "Download English speech model now? (y/n)"
if ($modelDownload -eq "y") {
    & $venv_python -m studio.fetch_model
    Write-Host "  Speech model downloaded." -ForegroundColor Green
} else {
    Write-Host "  Skipped. Run `python -m studio.fetch_model` later to download." -ForegroundColor Gray
}

# ---------------------------------------------------------------- 6. Launch
Write-Host "[6/6] Setup complete!" -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "  1. Edit .env and add your API keys (PEAKCUT_AI_KEY and any others you use)." -ForegroundColor Gray
Write-Host "  2. Start Leviathon:" -ForegroundColor Gray
Write-Host "      cd $ROOT" -ForegroundColor Gray
Write-Host "      $venv_python -m leviathon" -ForegroundColor Gray
Write-Host "  3. Open your browser to: http://127.0.0.1:8765" -ForegroundColor Gray
Write-Host ""
Write-Host "All 6 production skills are included in leviathon/skills.py." -ForegroundColor Gray
Write-Host "Custom skills can be uploaded as .md files from Layer 03 in the UI." -ForegroundColor Gray
Write-Host ""

# Offer to launch now
$launch = Read-Host "Launch Leviathon now? (y/n)"
if ($launch -eq "y") {
    Write-Host "Starting Leviathon… (Ctrl+C to stop)" -ForegroundColor Green
    & $venv_python -m leviathon
}
