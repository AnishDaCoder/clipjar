; Builds dist\ClipJar-Setup.exe from dist\ClipJar. Set APP_VERSION, then run: iscc installer\windows.iss
#define AppVersion GetEnv("APP_VERSION")
#if AppVersion == ""
  #error Set the APP_VERSION environment variable first
#endif

[Setup]
; Identifies the app to Windows, so updates replace the old version. Never change it.
AppId={{6E0B5C0B-3C55-4F0E-9B57-0C1B7D2A9E41}
AppName=ClipJar
AppVersion={#AppVersion}
AppPublisher=ClipJar contributors
DefaultDirName={autopf}\ClipJar
; Installs for the current user only, so no administrator password is needed.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
DisableDirPage=yes
WizardStyle=modern
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\ClipJar.exe
OutputDir=..\dist
OutputBaseFilename=ClipJar-Setup

[Tasks]
Name: desktopicon; Description: "Add a ClipJar icon to the desktop"

[InstallDelete]
; Clears libraries left over from an older version.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\ClipJar\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\ClipJar"; Filename: "{app}\ClipJar.exe"
Name: "{autodesktop}\ClipJar"; Filename: "{app}\ClipJar.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ClipJar.exe"; Description: "Open ClipJar"; Flags: nowait postinstall skipifsilent
