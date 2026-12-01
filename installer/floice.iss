; Inno Setup script for Floice. Build with scripts\build_installer.bat (needs Inno Setup 6, free).
; Installs per user (no admin rights needed) into %LOCALAPPDATA%\Programs\Floice.

#define AppName "Floice"
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#define AppExe "Floice.exe"

[Setup]
AppId={{6B0F3C1E-5C1D-4C8E-9C4B-F10CE0A1D1C3}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Floice contributors
AppPublisherURL=https://github.com/twarangupta/floice
AppSupportURL=https://github.com/twarangupta/floice/issues
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=FloiceSetup-{#AppVersion}
SetupIconFile=..\build\floice.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked
Name: "autostart"; Description: "Start Floice when Windows starts"; GroupDescription: "Startup:"

[Files]
Source: "..\dist\Floice\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Same value Floice's own "Start with Windows" switch uses, so the two stay in sync.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Floice"; \
    ValueData: """{app}\{#AppExe}"""; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExe}"; Description: "Start Floice now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{cmd}"; Parameters: "/C taskkill /IM {#AppExe} /F"; Flags: runhidden; RunOnceId: "StopFloice"

[UninstallDelete]
; Settings, history and the key in %APPDATA%\Floice are kept on purpose, so a reinstall keeps them.
Type: filesandordirs; Name: "{app}"
