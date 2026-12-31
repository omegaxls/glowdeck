; GlowDeck - Inno Setup 7 kurulum betigi (Turkce / English)
; Derleme: ISCC.exe installer\GlowDeckSetup.iss

#define UygulamaSurum "1.2.0"
#define UygulamaExe "GlowDeck.exe"
#define UygulamaAdi "GlowDeck"

[Setup]
AppId={{367BDEA0-9DE4-4F7D-A86D-45012A3BBAF0}
AppName={#UygulamaAdi}
AppVersion={#UygulamaSurum}
AppVerName={#UygulamaAdi} {#UygulamaSurum}
AppPublisher=omegaxls
AppPublisherURL=https://github.com/omegaxls/mrstar-led
AppSupportURL=https://github.com/omegaxls/mrstar-led/issues
AppUpdatesURL=https://github.com/omegaxls/mrstar-led/releases
DefaultDirName={autopf}\GlowDeck
DefaultGroupName={cm:UygulamaAdi}
DisableProgramGroupPage=yes
DisableWelcomePage=no
AllowNoIcons=yes
OutputDir=..\release
OutputBaseFilename=GlowDeckSetup-{#UygulamaSurum}
SetupIconFile=..\glowdeck.ico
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
VersionInfoCompany=omegaxls
VersionInfoVersion=1.2.0.0
VersionInfoProductName=GlowDeck
VersionInfoDescription=GlowDeck Setup
VersionInfoCopyright=Copyright (c) 2026 omegaxls

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
turkish.UygulamaAdi=GlowDeck
english.UygulamaAdi=GlowDeck
turkish.UygulamaAciklama=MR Star LED seridi, kasa, klavye ve fare isiklarini tek panelde kontrol eder
english.UygulamaAciklama=Control center for the MR Star LED strip, case, keyboard and mouse lights
turkish.EkGorevler=Ek gorevler:
english.EkGorevler=Additional tasks:
turkish.MasaustuKisayolu=Masaustu kisayolu olustur
english.MasaustuKisayolu=Create a desktop shortcut
turkish.BaslatAciklama=GlowDeck'i simdi baslat
english.BaslatAciklama=Launch GlowDeck now
turkish.KaldirMenu=Kaldir
english.KaldirMenu=Uninstall

[Tasks]
Name: "desktopicon"; Description: "{cm:MasaustuKisayolu}"; GroupDescription: "{cm:EkGorevler}"; Flags: checkedonce

[Files]
Source: "..\{#UygulamaExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\glowdeck.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.tr.md"; DestDir: "{app}"; DestName: "README.md"; Flags: ignoreversion; Languages: turkish
Source: "..\README.md"; DestDir: "{app}"; DestName: "README.md"; Flags: ignoreversion; Languages: english
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\CODE_SIGNING.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\settings.default.json"; DestDir: "{app}"; DestName: "settings.json"; Flags: onlyifdoesntexist
Source: "lang_tr.txt"; DestDir: "{app}"; DestName: "language.txt"; Flags: ignoreversion; Languages: turkish
Source: "lang_en.txt"; DestDir: "{app}"; DestName: "language.txt"; Flags: ignoreversion; Languages: english

[Icons]
Name: "{group}\{cm:UygulamaAdi}"; Filename: "{app}\{#UygulamaExe}"; WorkingDir: "{app}"; IconFilename: "{app}\glowdeck.ico"; Comment: "{cm:UygulamaAciklama}"
Name: "{group}\{cm:KaldirMenu}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{cm:UygulamaAdi}"; Filename: "{app}\{#UygulamaExe}"; WorkingDir: "{app}"; IconFilename: "{app}\glowdeck.ico"; Comment: "{cm:UygulamaAciklama}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#UygulamaExe}"; Description: "{cm:BaslatAciklama}"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN MrStarAmbiyans /F"; Flags: runhidden; RunOnceId: "MrStarAmbiyansGorev"
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN GlowDeckAmbiyans /F"; Flags: runhidden; RunOnceId: "GlowDeckAmbiyansGorev"

[UninstallDelete]
Type: files; Name: "{app}\control-settings.json"
Type: files; Name: "{app}\control.log"
Type: files; Name: "{app}\language.txt"
Type: files; Name: "{app}\peripheral-backup.json"
Type: files; Name: "{app}\ble-writes.log"
Type: files; Name: "{app}\ambience.log"
Type: files; Name: "{app}\ambience.pid"
Type: dirifempty; Name: "{app}"

[Code]
function UygulamaCalisiyor(): Boolean;
var
  Sonuc: Integer;
begin
  Result := False;
  if Exec(ExpandConstant('{cmd}'),
          '/C tasklist /FI "IMAGENAME eq GlowDeck.exe" /NH | find /I "GlowDeck.exe" >NUL || tasklist /FI "IMAGENAME eq GlowDeck.exe" /NH | find /I "GlowDeck.exe" >NUL',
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
  ExeYol := ExpandConstant('{app}\GlowDeck.exe');
  if FileExists(ExeYol) then
    Exec(ExeYol, '--cikis', '', SW_HIDE, ewWaitUntilTerminated, Sonuc);
  ExeYol := ExpandConstant('{app}\GlowDeck.exe');
  if FileExists(ExeYol) then
    Exec(ExeYol, '--cikis', '', SW_HIDE, ewWaitUntilTerminated, Sonuc);
  for I := 1 to 30 do
  begin
    Sleep(300);
    if not UygulamaCalisiyor() then
      Exit;
  end;
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM GlowDeck.exe /T /F',
       '', SW_HIDE, ewWaitUntilTerminated, Sonuc);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM GlowDeck.exe /T /F',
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
