; NSIS installer for the downloadable Nova Windows package.
; Build on Windows or Linux: makensis installer/nova_setup.nsi

Unicode true
Name "Nova"
OutFile "../dist/NovaSetup.exe"
InstallDir "$LOCALAPPDATA\Nova"
RequestExecutionLevel user
SetCompressor /SOLID lzma
BrandingText "Nova — Hey Nova"

!include "MUI2.nsh"
!define MUI_ABORTWARNING
!define MUI_ICON "../resources/nova.ico"
!define MUI_UNICON "../resources/nova.ico"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\NovaAssistant.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Launch Nova"
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "English"

Section "Nova" SecMain
  SetOutPath "$INSTDIR"
  File /r "../dist/NovaPortable/*.*"

  CreateDirectory "$SMPROGRAMS\Nova"
  CreateShortCut "$SMPROGRAMS\Nova\Nova.lnk" "$INSTDIR\NovaAssistant.exe"
  CreateShortCut "$SMPROGRAMS\Nova\Uninstall Nova.lnk" "$INSTDIR\Uninstall.exe"
  CreateShortCut "$DESKTOP\Nova.lnk" "$INSTDIR\NovaAssistant.exe"

  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Nova" "DisplayName" "Nova"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Nova" "UninstallString" "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Nova" "DisplayIcon" "$INSTDIR\NovaAssistant.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Nova" "Publisher" "Nova Assistant"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Nova" "DisplayVersion" "1.0.0"
SectionEnd

Section /o "Launch Nova when Windows starts" SecStartup
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "NovaAssistant" '"$INSTDIR\NovaAssistant.exe"'
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\Nova.lnk"
  Delete "$SMPROGRAMS\Nova\Nova.lnk"
  Delete "$SMPROGRAMS\Nova\Uninstall Nova.lnk"
  RMDir "$SMPROGRAMS\Nova"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "NovaAssistant"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Nova"
  RMDir /r "$INSTDIR"
SectionEnd
