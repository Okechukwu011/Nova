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

$Portable = Join-Path $Root "dist\Nova-Portable-1.0.0-win64.zip"
if (Test-Path $Portable) { Remove-Item $Portable }
Compress-Archive -Path (Join-Path $Root "dist\NovaAssistant\*") -DestinationPath $Portable
Write-Host "Built $Portable"

$Iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($Iscc) {
    & $Iscc (Join-Path $Root "installer\nova_setup.iss")
    Write-Host "Built NovaSetup.exe"
} else {
    Write-Host "Inno Setup not found. Install it to produce NovaSetup.exe, or use the portable zip."
}
