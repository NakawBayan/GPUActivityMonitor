; Capture hashes from the actual build each time the installer is compiled.
#define Runtime140Hash GetSHA256OfFile(AddBackslash(SourcePath) + "dist\GPU Activity Monitor\_internal\VCRUNTIME140.dll")
#define Runtime140_1Hash GetSHA256OfFile(AddBackslash(SourcePath) + "dist\GPU Activity Monitor\_internal\VCRUNTIME140_1.dll")

[Setup]
AppName=GPU Activity Monitor
AppVersion=0.69
PrivilegesRequired=lowest
DefaultDirName={autopf}\GPU Activity Monitor
DefaultGroupName=GPU Activity Monitor
DisableProgramGroupPage=yes
LicenseFile=setup_license.txt
UninstallDisplayIcon={app}\GPU Activity Monitor.exe
OutputDir=.\installer_out
OutputBaseFilename=GPUActivityMonitor_Setup
SetupIconFile=gpu_hud.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Messages]
LicenseLabel3=If you accept the terms below, click "I accept" and continue. Otherwise, click Cancel.
ButtonCancel=Cancel && Quit
ReadyLabel1=Ready to install [name]. Click "Accept and Install" to continue, or Cancel to quit.
ButtonInstall=Accept && Install

[Tasks]
Name: "startmenu"; Description: "Create a Start Menu shortcut"; GroupDescription: "Shortcuts:"
Name: "desktopicon"; Description: "Create a Desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked
Name: "startup"; Description: "Launch automatically when I sign in to Windows"; GroupDescription: "Startup:"; Flags: unchecked
Name: "notray"; Description: "Hide System Tray icon (minimal mode)"; GroupDescription: "Appearance:"; Flags: unchecked
Name: "notaskbar"; Description: "Hide Taskbar / Alt+Tab icon (minimal mode)"; GroupDescription: "Appearance:"; Flags: unchecked

[Files]
; Do not overwrite an identical Visual C++ runtime held by another process.
Source: "dist\GPU Activity Monitor\*"; DestDir: "{app}"; Excludes: "\_internal\VCRUNTIME140.dll,\_internal\VCRUNTIME140_1.dll"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "dist\GPU Activity Monitor\_internal\VCRUNTIME140.dll"; DestDir: "{app}\_internal"; Flags: ignoreversion; Check: RuntimeNeedsUpdate('{#Runtime140Hash}')
Source: "dist\GPU Activity Monitor\_internal\VCRUNTIME140_1.dll"; DestDir: "{app}\_internal"; Flags: ignoreversion; Check: RuntimeNeedsUpdate('{#Runtime140_1Hash}')
Source: "gpu_hud.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "EULA.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "third_party_licenses\*"; DestDir: "{app}\third_party_licenses"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\GPU Activity Monitor"; Filename: "{app}\GPU Activity Monitor.exe"; Parameters: "{code:GetAppParams}"; Tasks: startmenu
Name: "{autodesktop}\GPU Activity Monitor"; Filename: "{app}\GPU Activity Monitor.exe"; Parameters: "{code:GetAppParams}"; Tasks: desktopicon
Name: "{userstartup}\GPU Activity Monitor"; Filename: "{app}\GPU Activity Monitor.exe"; Parameters: "{code:GetAppParams}"; Tasks: startup

[Run]
Filename: "{app}\GPU Activity Monitor.exe"; Parameters: "{code:GetAppParams}"; Description: "Launch GPU Activity Monitor"; Flags: nowait postinstall skipifsilent

[Code]
function RuntimeNeedsUpdate(const ExpectedHash: String): Boolean;
var
  Target: String;
begin
  Target := ExpandConstant(CurrentFilename);
  Result := True;
  if FileExists(Target) then
  begin
    try
      Result := CompareText(GetSHA256OfFile(Target), ExpectedHash) <> 0;
    except
      Log('Could not compare the existing runtime file; it will be treated as needing an update.');
      Result := True;
    end;
  end;
  if Result then
    Log('Runtime file needs installation or update: ' + Target)
  else
    Log('Keeping identical runtime file: ' + Target);
end;

function GetAppParams(Param: String): String;
begin
  Result := '';
  if WizardIsTaskSelected('notray') then
    Result := Result + '--no-tray ';
  if WizardIsTaskSelected('notaskbar') then
    Result := Result + '--no-taskbar ';
  Result := Trim(Result);
end;
