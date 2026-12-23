#!/usr/bin/env bash
# Assemble a downloadable Windows package from Linux using embeddable CPython,
# Windows wheels, a native launcher, and NSIS.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${NOVA_BUILD_DIR:-/tmp/nova-win}"
STAGE="$ROOT/dist/NovaPortable"
PY_VER="3.12.8"
PY_ZIP="python-${PY_VER}-embed-amd64.zip"
PY_URL="https://www.python.org/ftp/python/${PY_VER}/${PY_ZIP}"

mkdir -p "$WORK/wheels" "$WORK/python" "$ROOT/dist" "$ROOT/resources"

if [[ ! -f "$WORK/$PY_ZIP" ]]; then
  curl -fsSL -o "$WORK/$PY_ZIP" "$PY_URL"
fi
rm -rf "$WORK/python"
mkdir -p "$WORK/python"
unzip -q -o "$WORK/$PY_ZIP" -d "$WORK/python"

python3 -m pip download -r "$ROOT/requirements.txt" -d "$WORK/wheels" \
  --platform win_amd64 --python-version 312 --implementation cp --only-binary=:all:
python3 -m pip download 'pynput>=1.7' pywin32 pycaw comtypes six pywin32-ctypes \
  -d "$WORK/wheels" --platform win_amd64 --python-version 312 --implementation cp --only-binary=:all: --no-deps
# Bundle offline speech recognition so the downloaded app can transcribe without extra installs.
python3 -m pip download 'faster-whisper>=1.0' 'onnxruntime>=1.17' \
  -d "$WORK/wheels" --platform win_amd64 --python-version 312 --implementation cp --only-binary=:all:

rm -rf "$STAGE"
mkdir -p "$STAGE/runtime/Lib/site-packages" "$STAGE/app"

cp -a "$WORK/python/." "$STAGE/runtime/"
cat > "$STAGE/runtime/python312._pth" <<'EOF'
python312.zip
.
Lib\site-packages
..\app
import site
EOF

python3 - "$WORK/wheels" "$STAGE/runtime/Lib/site-packages" <<'PY'
import sys, zipfile
from pathlib import Path
wheels = Path(sys.argv[1])
dest = Path(sys.argv[2])
for wheel in sorted(wheels.glob("*.whl")):
    with zipfile.ZipFile(wheel) as zf:
        zf.extractall(dest)
print(f"extracted {len(list(wheels.glob('*.whl')))} wheels")
for stray in dest.rglob("*.whl"):
    stray.unlink()
PY

# pywin32 DLLs must sit next to the embeddable interpreter.
if [[ -d "$STAGE/runtime/Lib/site-packages/pywin32_system32" ]]; then
  cp -a "$STAGE/runtime/Lib/site-packages/pywin32_system32/." "$STAGE/runtime/"
fi

# faster-whisper/ctranslate2 and onnxruntime need the MSVC runtime beside the interpreter.
QT_BIN="$STAGE/runtime/Lib/site-packages/PyQt6/Qt6/bin"
if [[ -d "$QT_BIN" ]]; then
  for dll in msvcp140.dll msvcp140_1.dll msvcp140_2.dll vcruntime140.dll vcruntime140_1.dll concrt140.dll; do
    if [[ -f "$QT_BIN/$dll" ]]; then
      cp -f "$QT_BIN/$dll" "$STAGE/runtime/$dll"
      if [[ -d "$STAGE/runtime/Lib/site-packages/ctranslate2" ]]; then
        cp -f "$QT_BIN/$dll" "$STAGE/runtime/Lib/site-packages/ctranslate2/$dll"
      fi
      if [[ -d "$STAGE/runtime/Lib/site-packages/onnxruntime/capi" ]]; then
        cp -f "$QT_BIN/$dll" "$STAGE/runtime/Lib/site-packages/onnxruntime/capi/$dll"
      fi
    fi
  done
fi

cp -a "$ROOT/src/nova" "$STAGE/app/nova"
find "$STAGE/app" -type d -name '__pycache__' -prune -exec rm -rf {} +
cp "$ROOT/README.md" "$STAGE/README.md"
cp "$ROOT/DOWNLOAD.txt" "$STAGE/DOWNLOAD.txt" 2>/dev/null || true
cp "$ROOT/resources/nova.ico" "$STAGE/nova.ico" 2>/dev/null || true

# Drop unused Qt modules so the downloadable installer stays smaller.
QT="$STAGE/runtime/Lib/site-packages/PyQt6/Qt6"
if [[ -d "$QT" ]]; then
  rm -rf "$QT/qml" "$QT/translations" "$QT/qsci"
  if [[ -d "$QT/bin" ]]; then
    find "$QT/bin" -type f \( \
      -iname 'Qt6Quick*' -o -iname 'Qt6Qml*' -o -iname 'Qt6Designer*' -o \
      -iname 'Qt6Bluetooth*' -o -iname 'Qt6Multimedia*' -o -iname 'Qt6SpatialAudio*' -o \
      -iname 'Qt63D*' -o -iname 'Qt6Charts*' -o -iname 'Qt6DataVisualization*' -o \
      -iname 'Qt6RemoteObjects*' -o -iname 'Qt6Sensors*' -o -iname 'Qt6Serial*' -o \
      -iname 'Qt6Web*' -o -iname 'Qt6Pdf*' -o -iname 'Qt6ShaderTools*' -o \
      -iname 'Qt6Labs*' -o -iname 'avcodec*' -o -iname 'avformat*' -o -iname 'avutil*' -o \
      -iname 'swscale*' -o -iname 'swresample*' \
    \) -delete
  fi
  if [[ -d "$QT/plugins" ]]; then
    rm -rf "$QT/plugins/assetimporters" "$QT/plugins/multimedia" "$QT/plugins/qmllint" \
           "$QT/plugins/qmlls" "$QT/plugins/sceneparsers" "$QT/plugins/sqldrivers" \
           "$QT/plugins/webview" "$QT/plugins/renderers" "$QT/plugins/position" \
           "$QT/plugins/sensors" "$QT/plugins/texttospeech"
  fi
fi
rm -f "$STAGE/runtime/Lib/site-packages/PyWin32.chm"

x86_64-w64-mingw32-gcc -municode -mwindows \
  "$ROOT/packaging/windows_launcher.c" \
  -o "$STAGE/NovaAssistant.exe" -lshlwapi

# Portable zip
(
  cd "$ROOT/dist"
  rm -f Nova-Portable-1.0.0-win64.zip Nova-Portable-1.0.0-win64.zip.part* \
        Nova-Portable-1.0.0-win64.7z Nova-Portable-1.0.0-win64.7z.part* \
        NovaSetup.exe.part*
  zip -qr Nova-Portable-1.0.0-win64.zip NovaPortable
  split -b 90M -d -a 2 Nova-Portable-1.0.0-win64.zip Nova-Portable-1.0.0-win64.zip.part
  if command -v 7z >/dev/null 2>&1; then
    7z a -t7z -mx=7 Nova-Portable-1.0.0-win64.7z NovaPortable >/dev/null
    split -b 90M -d -a 2 Nova-Portable-1.0.0-win64.7z Nova-Portable-1.0.0-win64.7z.part
  fi
)

# NSIS installer. OutFile in the script is relative to installer/.
makensis "$ROOT/installer/nova_setup.nsi"

(
  cd "$ROOT/dist"
  split -b 90M -d -a 2 NovaSetup.exe NovaSetup.exe.part
  sha256sum NovaSetup.exe NovaSetup.exe.part* Nova-Portable-1.0.0-win64.zip Nova-Portable-1.0.0-win64.7z \
    Nova-Portable-1.0.0-win64.zip.part* Nova-Portable-1.0.0-win64.7z.part* > SHA256SUMS.txt
  ls -lh NovaSetup.exe NovaSetup.exe.part* Nova-Portable-1.0.0-win64.zip Nova-Portable-1.0.0-win64.7z SHA256SUMS.txt
)
