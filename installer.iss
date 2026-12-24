; Build using build-installer.ps1 (version is taken from app.py).
#ifndef AppVersion
  #error AppVersion must be supplied by the build script
#endif

[Setup]
AppId={{45EE785C-A1C3-474A-8B52-66E59EE1D032}
AppName=Arkadia Telegram App
AppVersion={#AppVersion}
AppPublisher=JT4G
AppPublisherURL=https://jt4g.com
AppSupportURL=https://github.com/JT4G/Arkadia-Telegram-App
DefaultDirName={localappdata}\Programs\Arkadia Telegram App
DefaultGroupName=Arkadia Telegram App
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0
AppMutex=Local\ArkadiaTelegramApp
UninstallDisplayIcon={app}\Arkadia-Telegram-App.exe
OutputDir=dist
OutputBaseFilename=Arkadia-Telegram-App-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
VersionInfoVersion={#AppVersion}.0
VersionInfoCompany=JT4G
VersionInfoDescription=Arkadia Telegram App Setup
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "dist\Arkadia-Telegram-App.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\Arkadia Telegram App"; Filename: "{app}\Arkadia-Telegram-App.exe"
Name: "{userdesktop}\Arkadia Telegram App"; Filename: "{app}\Arkadia-Telegram-App.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Arkadia-Telegram-App.exe"; Description: "Launch Arkadia Telegram App"; Flags: nowait postinstall skipifsilent

; The DPAPI vault is deliberately not installed or removed.
