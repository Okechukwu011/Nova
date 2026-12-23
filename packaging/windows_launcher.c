/* Native Windows launcher for the downloadable Nova desktop app. */
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <shlwapi.h>
#include <stdio.h>

#pragma comment(lib, "shlwapi.lib")

static void dirname_of(wchar_t *path) {
    wchar_t *slash = wcsrchr(path, L'\\');
    if (slash) {
        *slash = L'\0';
    }
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, PWSTR cmd, int show) {
    (void)inst;
    (void)prev;
    (void)show;

    wchar_t exe_path[MAX_PATH];
    if (!GetModuleFileNameW(NULL, exe_path, MAX_PATH)) {
        return 1;
    }
    dirname_of(exe_path);

    wchar_t pythonw[MAX_PATH];
    wchar_t appdir[MAX_PATH];
    wchar_t cmdline[32768];
    _snwprintf(pythonw, MAX_PATH, L"%s\\runtime\\pythonw.exe", exe_path);
    _snwprintf(appdir, MAX_PATH, L"%s\\app", exe_path);

    if (GetFileAttributesW(pythonw) == INVALID_FILE_ATTRIBUTES) {
        MessageBoxW(NULL,
                    L"Nova runtime files are missing. Reinstall Nova from NovaSetup.exe.",
                    L"Nova",
                    MB_ICONERROR | MB_OK);
        return 2;
    }

    if (cmd && cmd[0]) {
        _snwprintf(cmdline, 32768, L"\"%s\" -m nova %s", pythonw, cmd);
    } else {
        _snwprintf(cmdline, 32768, L"\"%s\" -m nova", pythonw);
    }

    SetCurrentDirectoryW(exe_path);
    SetEnvironmentVariableW(L"PYTHONPATH", appdir);
    SetEnvironmentVariableW(L"PYTHONHOME", NULL);
    SetEnvironmentVariableW(L"NOVA_HOME", exe_path);

    wchar_t path_env[32768];
    wchar_t new_path[32768];
    DWORD path_len = GetEnvironmentVariableW(L"PATH", path_env, 32768);
    if (path_len == 0 || path_len >= 32768) {
        path_env[0] = L'\0';
    }
    _snwprintf(
        new_path,
        32768,
        L"%s\\runtime;%s\\runtime\\Lib\\site-packages\\PyQt6\\Qt6\\bin;%s\\runtime\\Lib\\site-packages\\ctranslate2;%s",
        exe_path,
        exe_path,
        exe_path,
        path_env);
    SetEnvironmentVariableW(L"PATH", new_path);

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof(si));
    ZeroMemory(&pi, sizeof(pi));
    si.cb = sizeof(si);

    if (!CreateProcessW(pythonw, cmdline, NULL, NULL, FALSE, 0, NULL, exe_path, &si, &pi)) {
        MessageBoxW(NULL, L"Nova could not start its runtime.", L"Nova", MB_ICONERROR | MB_OK);
        return 3;
    }
    CloseHandle(pi.hThread);
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    return (int)code;
}
