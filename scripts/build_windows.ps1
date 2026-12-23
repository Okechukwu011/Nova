# Build a standalone NovaAssistant.exe with PyInstaller.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "=== Building NovaAssistant.exe ==="

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    python -m venv .venv
}

$Python = ".\.venv\Scripts\python.exe"
& $Python -m pip install --upgrade pip
& $Python -m pip install -r requirements.txt
& $Python -m pip install -e .
& $Python -m pip install pyinstaller

& $Python -m PyInstaller --noconfirm --clean packaging\nova.spec

$Exe = Join-Path $Root "dist\NovaAssistant\NovaAssistant.exe"
if (-not (Test-Path $Exe)) {
    $Exe = Join-Path $Root "dist\NovaAssistant.exe"
}
if (-not (Test-Path $Exe)) {
    throw "PyInstaller did not produce NovaAssistant.exe"
}

Write-Host "Built $Exe"
Write-Host "Optional: compile installer\nova_setup.iss with Inno Setup to produce NovaSetup.exe"
