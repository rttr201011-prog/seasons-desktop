#define MyAppName "Seasons Desktop"
#define MyAppVersion "0.2.0"
#define MyAppPublisher "Seasons Desktop"
#define MyAppExeName "SeasonsDesktop.exe"

[Setup]
AppId={{8D6E4A7B-3B19-4C8B-9F24-6E3B0A1F2C90}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableWelcomePage=no
DisableDirPage=no
DisableProgramGroupPage=yes
OutputDir=..\..\dist
OutputBaseFilename=SeasonsDesktop-Setup-Win10-11
SetupIconFile=..\..\assets\icon.ico
WizardImageFile=..\..\assets\wizard_large.bmp
WizardSmallImageFile=..\..\assets\wizard_small.bmp
WizardStyle=modern
WizardResizable=no
Compression=lzma2/ultra64
SolidCompression=yes
PrivilegesRequired=lowest
ShowLanguageDialog=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
russian.AutostartTask=Запускать вместе с Windows
russian.AdditionalGroup=Дополнительно:
english.AutostartTask=Launch automatically with Windows
english.AdditionalGroup=Additional options:

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "{cm:AutostartTask}"; GroupDescription: "{cm:AdditionalGroup}"

[Files]
Source: "..\..\dist\SeasonsDesktop\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "SeasonsDesktop"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
