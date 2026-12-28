; MR Star Kontrol — Inno Setup 7 kurulum betiği (Türkçe / English)
; Derleme: ISCC.exe installer\MRStarSetup.iss

#define UygulamaSurum "1.0.0"
#define UygulamaExe "MRStarControl.exe"

[Setup]
AppId={{367BDEA0-9DE4-4F7D-A86D-45012A3BBAF0}
AppName=MR Star Control
AppVersion={#UygulamaSurum}
AppVerName=MR Star Control {#UygulamaSurum}
DefaultDirName={autopf}\MR Star Control
DefaultGroupName={cm:UygulamaAdi}
DisableProgramGroupPage=yes
DisableWelcomePage=no
AllowNoIcons=yes
OutputDir=..\release
OutputBaseFilename=MRStarSetup-{#UygulamaSurum}
SetupIconFile=..\mrstar.ico
UninstallDisplayIcon={app}\{#UygulamaExe}
UninstallDisplayName={cm:UygulamaAdi}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ShowLanguageDialog=yes
UsePreviousLanguage=no
LanguageDetectionMethod=uilanguage
VersionInfoVersion=1.0.0.0
VersionInfoProductName=MR Star Control
VersionInfoDescription=MR Star Control Setup

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
turkish.UygulamaAdi=MR Star Kontrol
english.UygulamaAdi=MR Star Control
turkish.UygulamaAciklama=MR Star LED şeridi ve kasa ışıkları kontrol merkezi
english.UygulamaAciklama=Control center for the MR Star LED strip and case lights
turkish.EkGorevler=Ek görevler:
english.EkGorevler=Additional tasks:
turkish.MasaustuKisayolu=Masaüstü kısayolu oluştur
english.MasaustuKisayolu=Create a desktop shortcut
turkish.BaslatAciklama=MR Star Kontrol'ü şimdi başlat
english.BaslatAciklama=Launch MR Star Control now
turkish.KaldirMenu=Kaldır
english.KaldirMenu=Uninstall

[Tasks]
Name: "desktopicon"; Description: "{cm:MasaustuKisayolu}"; GroupDescription: "{cm:EkGorevler}"; Flags: checkedonce

[Files]
Source: "..\{#UygulamaExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\mrstar.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\settings.json"; DestDir: "{app}"; Flags: onlyifdoesntexist
Source: "lang_tr.txt"; DestDir: "{app}"; DestName: "language.txt"; Flags: ignoreversion; Languages: turkish
Source: "lang_en.txt"; DestDir: "{app}"; DestName: "language.txt"; Flags: ignoreversion; Languages: english

[Icons]
Name: "{group}\{cm:UygulamaAdi}"; Filename: "{app}\{#UygulamaExe}"; WorkingDir: "{app}"; IconFilename: "{app}\mrstar.ico"; Comment: "{cm:UygulamaAciklama}"
Name: "{group}\{cm:KaldirMenu}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{cm:UygulamaAdi}"; Filename: "{app}\{#UygulamaExe}"; WorkingDir: "{app}"; IconFilename: "{app}\mrstar.ico"; Comment: "{cm:UygulamaAciklama}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#UygulamaExe}"; Description: "{cm:BaslatAciklama}"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\control-settings.json"
Type: files; Name: "{app}\control.log"
Type: files; Name: "{app}\language.txt"
Type: dirifempty; Name: "{app}"

[Code]
function UygulamaCalisiyor(): Boolean;
var
  Sonuc: Integer;
begin
  Result := False;
  if Exec(ExpandConstant('{cmd}'),
          '/C tasklist /FI "IMAGENAME eq MRStarControl.exe" /NH | find /I "MRStarControl.exe" >NUL',
          '', SW_HIDE, ewWaitUntilTerminated, Sonuc) then
    Result := (Sonuc = 0);
end;

procedure UygulamayiKapat();
var
  Sonuc, I: Integer;
  ExeYol: String;
begin
  if not UygulamaCalisiyor() then
    Exit;
  ExeYol := ExpandConstant('{app}\MRStarControl.exe');
  if FileExists(ExeYol) then
    Exec(ExeYol, '--cikis', '', SW_HIDE, ewWaitUntilTerminated, Sonuc);
  for I := 1 to 30 do
  begin
    Sleep(300);
    if not UygulamaCalisiyor() then
      Exit;
  end;
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM MRStarControl.exe /T /F',
       '', SW_HIDE, ewWaitUntilTerminated, Sonuc);
  Sleep(500);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    UygulamayiKapat();
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    UygulamayiKapat();
end;
