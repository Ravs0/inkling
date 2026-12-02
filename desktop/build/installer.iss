; Inno Setup script: Inkling-Setup-<version>.exe. Installs per user (no admin prompt), like most desktop helpers.
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{7B0E2C55-3A2D-4F6E-9C1A-1D6B5E9F4A21}
AppName=Inkling
AppVersion={#AppVersion}
AppPublisher=Inkling
DefaultDirName={localappdata}\Programs\Inkling
DefaultGroupName=Inkling
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=output
OutputBaseFilename=Inkling-Setup-{#AppVersion}
SetupIconFile=inkling.ico
UninstallDisplayIcon={app}\Inkling.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#ifexist "EULA.txt"
LicenseFile=EULA.txt
#endif

[Tasks]
Name: "desktopicon"; Description: "Put an Inkling shortcut on the desktop"
Name: "startup"; Description: "Start Inkling when I sign in to Windows"

[Files]
Source: "dist\Inkling\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\Inkling"; Filename: "{app}\Inkling.exe"
Name: "{userdesktop}\Inkling"; Filename: "{app}\Inkling.exe"; Tasks: desktopicon
Name: "{userstartup}\Inkling"; Filename: "{app}\Inkling.exe"; Tasks: startup

[Run]
Filename: "{app}\Inkling.exe"; Description: "Start Inkling now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{cmd}"; Parameters: "/C taskkill /IM Inkling.exe /F"; Flags: runhidden; RunOnceId: "StopInkling"

[UninstallDelete]
Type: files; Name: "{userstartup}\Inkling.lnk"
