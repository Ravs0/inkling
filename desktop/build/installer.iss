; Inno Setup script (6.3 or newer): Inkling-Setup-<version>.exe. Installs per user (no admin prompt), like most
; desktop helpers. Everything Inkling needs is inside: customers install nothing else.
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{7B0E2C55-3A2D-4F6E-9C1A-1D6B5E9F4A21}
AppName=Inkling
AppVersion={#AppVersion}
AppVerName=Inkling {#AppVersion}
AppPublisher=Inkling
DefaultDirName={localappdata}\Programs\Inkling
DefaultGroupName=Inkling
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir=output
OutputBaseFilename=Inkling-Setup-{#AppVersion}
SetupIconFile=inkling.ico
UninstallDisplayIcon={app}\Inkling.exe
UninstallDisplayName=Inkling
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#ifexist "EULA.txt"
LicenseFile=EULA.txt
#endif

[Tasks]
Name: "desktopicon"; Description: "Put an Inkling shortcut on the desktop"
; Starting with Windows is chosen in Inkling's own welcome screen (and Settings), so it is not asked twice here.

[InstallDelete]
; An update replaces the whole app folder, so files from an older version never mix with the new one.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\Inkling\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{userprograms}\Inkling"; Filename: "{app}\Inkling.exe"
Name: "{userdesktop}\Inkling"; Filename: "{app}\Inkling.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Inkling.exe"; Description: "Start Inkling now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/IM Inkling.exe /F"; Flags: runhidden; RunOnceId: "StopInkling"

[UninstallDelete]
; The shortcut Inkling puts in the Startup folder when "Start Inkling when I sign in" is on.
Type: files; Name: "{userstartup}\Inkling.lnk"
