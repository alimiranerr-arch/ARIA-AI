#define MyAppName "ARIA"
#define MyAppVersion "0.2.0"
#define MyAppPublisher "ARIA Project"
#define MyAppExeName "ARIA.exe"
[Setup]
AppId={{8C3B7F6A-4A9D-4A42-9B87-8A1A00000002}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\ARIA
DefaultGroupName=ARIA
DisableProgramGroupPage=yes
OutputDir=..\..\dist\installer
OutputBaseFilename=ARIA-Setup-x64
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardSizePercent=110
CloseApplications=yes
[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
[Tasks]
Name: "desktopicon"; Description: "Masaüstüne kısayol oluştur"; GroupDescription: "Ek seçenekler:"; Flags: unchecked
[Files]
Source: "..\..\dist\ARIA\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\ARIA"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\ARIA"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "ARIA'yı başlat"; Flags: postinstall nowait skipifsilent
