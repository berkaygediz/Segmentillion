#define AppName "Segmentillion"

#define AppVersion GetEnv("SEGMENTILLION_VERSION")
#if AppVersion == ""
  #define AppVersion "1.0.0.0"
#endif

#define AppArch GetEnv("SEGMENTILLION_ARCH")
#if AppArch == ""
  #define AppArch "x64"
#endif

#define SourceDir GetEnv("SEGMENTILLION_SOURCE")
#define OutputDir GetEnv("SEGMENTILLION_OUTPUT")
#if OutputDir == ""
  #define OutputDir "..\dist"
#endif

#define OutputBase GetEnv("SEGMENTILLION_BASENAME")
#if OutputBase == ""
  #define OutputBase "Segmentillion-Setup"
#endif

[Setup]
AppId={{6B0A3C1E-5D6F-4C1E-9D2A-3E8C4B7F1A20}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Berkay Gediz
AppCopyright=Copyright 2025-2026 Berkay Gediz
VersionInfoVersion={#AppVersion}
VersionInfoCompany=Berkay Gediz
VersionInfoDescription=Segmentillion word processor installer
VersionInfoProductName=Segmentillion
VersionInfoProductVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Segmentillion
DefaultGroupName=Segmentillion
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir={#OutputDir}
OutputBaseFilename={#OutputBase}
SetupIconFile=..\segmentillion_icon.ico
UninstallDisplayIcon={app}\Segmentillion.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ChangesAssociations=yes
LicenseFile=..\LICENSE
#if AppArch == "arm64"
ArchitecturesAllowed=arm64
ArchitecturesInstallIn64BitMode=arm64
#else
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#endif

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "fileassoc"; Description: "Associate .segdoc4 files with Segmentillion"; GroupDescription: "File associations:"; Flags: checkedonce

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Segmentillion"; Filename: "{app}\Segmentillion.exe"
Name: "{autodesktop}\Segmentillion"; Filename: "{app}\Segmentillion.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Segmentillion.exe"; Description: "{cm:LaunchProgram,Segmentillion}"; Flags: nowait postinstall skipifsilent

[Registry]
Root: HKA; Subkey: "Software\Classes\.segdoc4"; ValueType: string; ValueName: ""; ValueData: "Segmentillion.Document"; Flags: uninsdeletevalue; Tasks: fileassoc
Root: HKA; Subkey: "Software\Classes\Segmentillion.Document"; ValueType: string; ValueName: ""; ValueData: "Segmentillion Document"; Flags: uninsdeletekey; Tasks: fileassoc
Root: HKA; Subkey: "Software\Classes\Segmentillion.Document\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\Segmentillion.exe,0"; Tasks: fileassoc
Root: HKA; Subkey: "Software\Classes\Segmentillion.Document\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Segmentillion.exe"" ""%1"""; Tasks: fileassoc
