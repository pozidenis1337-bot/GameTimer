#define MyAppName "Game Timer"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Game Timer"
#define MyAppExeName "GameTimer.exe"
[Setup]
AppId={{8F9F4D6C-1C21-4E63-9A2B-3C2D8B8A7E10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Game Timer
DefaultGroupName=Game Timer
OutputDir=..\release
OutputBaseFilename=GameTimerSetup
SetupIconFile=..\assets\GameTimer.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
CloseApplications=force
RestartApplications=no
[Files]
Source: "..\dist\GameTimer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Game Timer"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\_internal\assets\GameTimer.ico"
Name: "{userdesktop}\Game Timer"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\_internal\assets\GameTimer.ico"
[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Запустить Game Timer"; Flags: postinstall nowait skipifsilent
[UninstallDelete]
; Пользовательская статистика в %USERPROFILE%\.game_time_tracker не удаляется.
