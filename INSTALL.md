# Install Nova on Windows

Nova is downloadable Windows software. You do not need Python, Git, or a compiler.

## What you need

- Windows 10 or Windows 11, 64-bit
- A working microphone
- About 200 MB of free disk space for the download, plus room to install

## Download

1. Open the latest release: [https://github.com/Okechukwu011/Nova/releases/latest](https://github.com/Okechukwu011/Nova/releases/latest)
2. Download **NovaSetup.exe**. This is the recommended installer.
3. Optional portable builds:
   - `Nova-Portable-1.0.0-win64.7z`
   - `Nova-Portable-1.0.0-win64.zip`

## Install with NovaSetup.exe

1. Double-click `NovaSetup.exe`.
2. If Windows SmartScreen appears, choose **More info**, then **Run anyway**. This build is unsigned.
3. Follow the installer prompts. The default location is your user AppData folder.
4. Leave **Launch Nova** checked, or start **Nova** later from the Start menu or desktop shortcut.

## First launch

1. Allow microphone access when Windows asks.
2. Complete the **Nova Voice Enrollment** wizard. Speak “Hey Nova” and the prompted phrases 3–5 times.
3. After enrollment, say **Hey Nova**.

The first speech-recognition use may download a local Whisper model into `%APPDATA%\Nova\models`. That step needs an internet connection once.

## Portable install

1. Download `Nova-Portable-1.0.0-win64.7z` or `Nova-Portable-1.0.0-win64.zip`.
2. Extract the archive.
3. Open the extracted folder and run `NovaAssistant.exe`.

Keep the `runtime` and `app` folders next to `NovaAssistant.exe`.

## Uninstall

- Installed copy: Start menu → **Nova** → **Uninstall Nova**, or Windows Settings → Apps.
- Portable copy: delete the extracted folder.

Settings, notes, and the voiceprint stay in `%APPDATA%\Nova` unless you delete that folder.

## Developer install from source

1. Install Python 3.10+ from [python.org](https://www.python.org/downloads/windows/). Check **Add python.exe to PATH**.
2. Clone this repository.
3. Run `scripts\install.bat`.
4. Start Nova with `scripts\run.bat`.
