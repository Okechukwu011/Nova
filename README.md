# Nova — “Hey Nova”

Nova is a native **Windows 10/11** voice-activated desktop assistant. Say **Hey Nova**, and it wakes, verifies the owner’s voice, listens for a command, and acts on the PC — similar to “Hey Siri” or “Hey Bixby”, built for Windows.

Nova is a desktop application (system tray + floating voice overlay). It is not a web app.

## Features

- Always-on wake word **Hey Nova** (configurable) with VAD, pluggable backends (`openWakeWord`, acoustic templates, phonetic matching, Whisper-tiny fallback)
- Global hotkey (`Ctrl+Shift+Space`) and optional push-to-talk
- Owner **voiceprint enrollment** and cosine-similarity speaker verification, with an ONNX backend when available and a NumPy/SciPy MFCC fallback that does not need PyTorch
- Offline `faster-whisper` STT and OpenAI-compatible cloud Whisper, with automatic fallback
- Neural `edge-tts` voices and offline Windows SAPI (`pyttsx3`), with barge-in (Esc or speaking stops playback)
- Hybrid brain: **OpenAI**, **xAI Grok**, **Anthropic Claude**, and **local Ollama**, with tool calling and short-term memory
- Real Windows controls: apps, URLs, search, volume, media, lock, sleep, screenshot, clipboard, dictation, timers, notes, file search, date/time, PC status
- Safety gates for shutdown/restart and arbitrary shell commands
- System tray, Siri-style overlay, Settings, and first-run enrollment wizard
- API keys stored in Windows Credential Manager via `keyring`, with a local fallback

## Requirements

- Windows 10 or Windows 11
- Python **3.10+** (64-bit recommended)
- A working microphone
- Optional: [Ollama](https://ollama.com) for local models, or an OpenAI / xAI / Anthropic API key
- Optional: `faster-whisper` for offline speech recognition

## Install on Windows

1. Install Python 3.10+ from [python.org](https://www.python.org/downloads/windows/). Check **Add python.exe to PATH**.
2. Open Command Prompt in this folder and run:

```bat
scripts\install.bat
```

3. Start Nova:

```bat
scripts\run.bat
```

Or:

```bat
.venv\Scripts\python.exe -m nova
```

On first launch Nova opens the **Voice Enrollment Wizard**. Speak “Hey Nova” and the calibration phrases 3–5 times. Audio and the voiceprint stay on this PC.

## First-run voice enrollment

1. Allow microphone access if Windows asks.
2. Click **Record**, speak the prompted phrase, then **Stop**.
3. Repeat until the wizard finishes (at least 3 samples).
4. Leave **Owner Lock** on in Settings → Voice Lock if Nova should ignore other speakers.
5. Use **Test verification** and the live mic meter after enrollment. Re-enroll any time from the tray or Settings.

If verification is too strict or too loose, move the sensitivity slider. Higher values demand a closer match.

## API keys and Ollama

Open **Settings → AI Backend**.

| Provider | What to set |
| --- | --- |
| OpenAI | API key + model (`gpt-4o`, `gpt-4o-mini`, or a custom name) |
| xAI Grok | API key + model. Requests go to `https://api.x.ai/v1` |
| Anthropic Claude | API key + model |
| Local Ollama | Start Ollama, keep `http://localhost:11434`, click **Test Ollama connection**. Nova lists installed models automatically. |

Keys are stored with `keyring` (Windows Credential Manager). If that is unavailable, Nova falls back to a user-only file under `%APPDATA%\Nova`.

For cloud speech-to-text, Nova reuses the OpenAI key unless you set a dedicated cloud STT key.

## Wake word, hotkey, and barge-in

- Default wake phrase: `hey nova` (Settings → General)
- Default hotkey: `Ctrl+Shift+Space`
- Push-to-talk: enable it and use `Ctrl+Shift+N`
- Press **Esc** to interrupt Nova while it is speaking

Wake detection tries, in order: openWakeWord (if installed), enrolled acoustic templates, phonetic/STT matching, and Whisper-tiny when `faster-whisper` is present. No paid wake-word key is required.

## Windows tools and safety

Nova can open and close common apps (Chrome, Edge, VS Code, Notepad, Calculator, File Explorer, Spotify, and others), open URLs, search the web, change volume, control media, lock the screen, take screenshots, read/write the clipboard, type into the active window, set timers and reminders, save notes, search files, and report battery/CPU/RAM.

**Shutdown, restart, and arbitrary shell commands are off by default.** Enable them in Settings → Windows Tools. Destructive actions still ask for confirmation unless you turn confirmation off.

Launch at Windows startup writes `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.

## Build a standalone `.exe`

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

This creates `dist\NovaAssistant\NovaAssistant.exe` via PyInstaller (`packaging\nova.spec`).

To build a setup wizard, install [Inno Setup](https://jrsoftware.org/isinfo.php) and compile:

```bat
iscc installer\nova_setup.iss
```

The GitHub Actions workflow `.github/workflows/build-windows.yml` runs tests, builds the Windows executable, and uploads the artifact.

## Development and tests

```bat
python -m pip install -r requirements-dev.txt
python -m pip install -e .
pytest
```

Tests mock Windows Registry, Win32, SAPI, and `pycaw` when they run on Linux. UI smoke tests use Qt’s offscreen platform.

## Project layout

```
src/nova/           Application package
  audio/            Capture, VAD, end-of-speech
  wake/             Wake-word backends and state machine
  voiceprint/       Enrollment and speaker verification
  stt/ tts/ llm/    Speech and hybrid AI providers
  tools/            Windows control tools and safety
  ui/               Tray, overlay, settings, enrollment
scripts/            install.bat, run.bat, build_windows.ps1
packaging/nova.spec PyInstaller spec
installer/          Inno Setup script
tests/              Automated tests
```

## Privacy

Wake audio, enrollment samples, notes, and settings stay in `%APPDATA%\Nova` unless you choose a cloud STT or LLM provider. Cloud providers receive only the audio or text needed for that request.

## License

MIT
