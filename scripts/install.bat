@echo off
setlocal
cd /d "%~dp0\.."

echo === Nova installer ===
where python >nul 2>&1
if errorlevel 1 (
  echo Python 3.10+ is required. Install it from https://www.python.org/downloads/windows/
  echo Make sure "Add python.exe to PATH" is checked.
  exit /b 1
)

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
  echo Nova needs Python 3.10 or newer.
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  python -m venv .venv
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .

echo.
echo Optional local speech models:
echo   pip install faster-whisper
echo   pip install openwakeword onnxruntime
echo.
echo Install complete. Run scripts\run.bat to start Nova.
endlocal
