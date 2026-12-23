"""Nova — Hey Nova, a Windows voice-activated AI desktop assistant."""

from __future__ import annotations

import os
import sys
from pathlib import Path

__version__ = "1.0.0"
__app_name__ = "Nova"


def _register_windows_dll_directories() -> None:
    """Make bundled MSVC/Qt/STT DLLs visible to the embeddable interpreter."""
    if sys.platform != "win32" or not hasattr(os, "add_dll_directory"):
        return
    runtime = Path(sys.executable).resolve().parent
    candidates = [
        runtime,
        runtime / "Lib" / "site-packages" / "PyQt6" / "Qt6" / "bin",
        runtime / "Lib" / "site-packages" / "ctranslate2",
        runtime / "Lib" / "site-packages" / "onnxruntime" / "capi",
        runtime / "Lib" / "site-packages" / "numpy.libs",
        runtime / "Lib" / "site-packages" / "scipy.libs",
    ]
    for path in candidates:
        if path.is_dir():
            try:
                os.add_dll_directory(str(path))
            except OSError:
                pass


_register_windows_dll_directories()
