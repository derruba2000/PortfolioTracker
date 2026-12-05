#ifndef AppVersion
  #error AppVersion must be supplied
#endif

[Setup]
AppId={{C3A7F219-4D81-4B6E-9A52-1E6C8B3D7F21}
AppName=PortfolioTracker
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\PortfolioTracker
DefaultGroupName=PortfolioTracker
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=PortfolioTracker-Windows-x64-Setup
SetupIconFile=..\build\Icon_Portfolio_Tracker.ico
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\portfolio-app.exe

[Files]
Source: "..\dist\PortfolioTracker\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\PortfolioTracker"; Filename: "{app}\portfolio-app.exe"; Parameters: "--inbrowser"
