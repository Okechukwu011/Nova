; Inno Setup script for Nova — Hey Nova Windows voice assistant
; Compile with: iscc installer\nova_setup.iss

#define MyAppName "Nova"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Nova Assistant"
#define MyAppExeName "NovaAssistant.exe"

[Setup]
AppId={{8F3C2A91-6B47-4E1D-9C55-A1B2C3D4E5F6}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Nova
DefaultGroupName=Nova
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=NovaSetup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest
SetupIconFile=
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"
Name: "startup"; Description: "Launch Nova when Windows starts"; GroupDescription: "Startup:"

[Files]
Source: "..\dist\NovaAssistant\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Nova"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall Nova"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Nova"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "NovaAssistant"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch Nova"; Flags: nowait postinstall skipifsilent
