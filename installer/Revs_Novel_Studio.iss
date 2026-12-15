; =============================================================================
; Revs Novel Studio v0.9 Master Edition — Inno Setup 6 Kurulum & İndirici
; Kurulum Dizini : C:\Program Files\Revs\Revs_Novel_Studio
; Merkezi Veri   : C:\ProgramData\Revs\NovelStudio
; Kütüphane      : C:\Revs_Library\Novels (kurulumda özelleştirilebilir)
; Hub Manifest   : C:\ProgramData\Revs\installed\revs_novel_studio.json
; =============================================================================

#define MyAppName "Revs Novel Studio"
#define MyAppVersion "0.9.0"
#define MyAppPublisher "Revs Studio"
#define MyAppExeName "Revs_Novel_Studio.exe"
#define MyAppId "{{5B9C2D41-7E18-4A63-9F20-3D4E8120A702}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} v{#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={commonpf64}\Revs\Revs_Novel_Studio
DisableProgramGroupPage=yes
DefaultGroupName={#MyAppName}
OutputDir=..\release
OutputBaseFilename=Revs_Novel_Studio_Setup
SetupIconFile=..\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} v{#MyAppVersion}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
LanguageDetectionMethod=uilanguage
ShowLanguageDialog=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[CustomMessages]
english.UninstallApp=Uninstall {#MyAppName}
turkish.UninstallApp={#MyAppName} Kaldır
english.LaunchApp=Launch {#MyAppName}
turkish.LaunchApp={#MyAppName} uygulamasını başlat
english.LibPageTitle=Novel Library Folder
turkish.LibPageTitle=Novel Kütüphanesi Klasörü
english.LibPageSub=Choose where downloaded and translated novels will be stored.
turkish.LibPageSub=İndirilen ve çevrilen novellerin saklanacağı klasörü seçin.
english.LibPageDesc=The default folder is set to C:\Revs_Library\Novels. You can choose another drive (e.g. D:\Revs_Library\Novels) if preferred.
turkish.LibPageDesc=Varsayılan klasör C:\Revs_Library\Novels olarak ayarlanmıştır. İsterseniz başka bir sürücü (ör. D:\Revs_Library\Novels) seçebilirsiniz.
english.LibDirPrompt=Library Folder:
turkish.LibDirPrompt=Kütüphane Klasörü:
english.DlPageTitle=Downloading Required Components
turkish.DlPageTitle=Gerekli Bileşenler İndiriliyor
english.DlPageSub=Microsoft Edge WebView2 Runtime is missing; downloading automatically...
turkish.DlPageSub=Microsoft Edge WebView2 Runtime eksik; otomatik olarak indiriliyor...
english.Wv2FailedTitle=Microsoft Edge WebView2 Runtime could not be downloaded (offline or network blocked):
turkish.Wv2FailedTitle=Microsoft Edge WebView2 Runtime indirilemedi (çevrimdışı ortam veya ağ engeli):
english.Wv2ContinueAsk=Do you want to continue installation without WebView2? (You can install Microsoft WebView2 Runtime later.)
turkish.Wv2ContinueAsk=Kuruluma WebView2 olmadan devam etmek ister misiniz? (Daha sonra Microsoft WebView2 Runtime kurabilirsiniz.)

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Dirs]
Name: "{commonappdata}\Revs"; Permissions: users-modify
Name: "{commonappdata}\Revs\NovelStudio"; Permissions: users-modify
Name: "{commonappdata}\Revs\NovelStudio\WebView2_Data"; Permissions: users-modify
Name: "{commonappdata}\Revs\installed"; Permissions: users-modify
Name: "{code:GetLibraryDir}"; Permissions: users-modify
Name: "{code:GetLibraryDir}\Novels"; Permissions: users-modify
Name: "{code:GetLibraryDir}\Covers"; Permissions: users-modify
Name: "{code:GetLibraryDir}\Exports"; Permissions: users-modify
Name: "{code:GetLibraryDir}\Backups"; Permissions: users-modify

[Files]
Source: "..\dist\Revs_Novel_Studio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallApp}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\installed_mode.flag"

[Code]
var
  LibraryDirPage: TInputDirWizardPage;
  DownloadPage: TDownloadWizardPage;
  NeedWebView2: Boolean;

function EscapeJsonStr(const S: String): String;
var
  Res: String;
begin
  Res := S;
  StringChangeEx(Res, '\', '\\', True);
  StringChangeEx(Res, '"', '\"', True);
  Result := Res;
end;

function GetLibraryDir(Param: String): String;
begin
  if Assigned(LibraryDirPage) and (Trim(LibraryDirPage.Values[0]) <> '') then
    Result := RemoveBackslashUnlessRoot(Trim(LibraryDirPage.Values[0]))
  else
    Result := 'C:\Revs_Library\Novels';
end;

function GetDataDir(): String;
begin
  Result := ExpandConstant('{commonappdata}\Revs\NovelStudio');
end;

function GetManifestPath(): String;
begin
  Result := ExpandConstant('{commonappdata}\Revs\installed\revs_novel_studio.json');
end;

function IsWebView2Installed(): Boolean;
var
  Version: String;
  ClientKey: String;
begin
  ClientKey := 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  if RegQueryStringValue(HKLM, ClientKey, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0') then
  begin
    Result := True;
    Exit;
  end;
  ClientKey := 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  if RegQueryStringValue(HKLM, ClientKey, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0') then
  begin
    Result := True;
    Exit;
  end;
  if RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0') then
  begin
    Result := True;
    Exit;
  end;
  Result := False;
end;

function OnDownloadProgress(const Url, FileName: String; const Progress, ProgressMax: Int64): Boolean;
begin
  Result := True;
end;

procedure InitializeWizard();
begin
  LibraryDirPage := CreateInputDirPage(
    wpSelectDir,
    ExpandConstant('{cm:LibPageTitle}'),
    ExpandConstant('{cm:LibPageSub}'),
    ExpandConstant('{cm:LibPageDesc}'),
    False,
    'Novels'
  );
  LibraryDirPage.Add(ExpandConstant('{cm:LibDirPrompt}'));
  LibraryDirPage.Values[0] := 'C:\Revs_Library\Novels';

  DownloadPage := CreateDownloadPage(
    ExpandConstant('{cm:DlPageTitle}'),
    ExpandConstant('{cm:DlPageSub}'),
    @OnDownloadProgress
  );
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Answer: Integer;
begin
  Result := True;
  if CurPageID = wpReady then
  begin
    NeedWebView2 := not IsWebView2Installed();

    if NeedWebView2 then
    begin
      DownloadPage.Clear;
      DownloadPage.Add('https://go.microsoft.com/fwlink/p/?LinkId=2124703', 'MicrosoftEdgeWebview2Setup.exe', '');

      DownloadPage.Show;
      try
        try
          DownloadPage.Download;
        except
          if DownloadPage.AbortedByUser then
          begin
            Result := False;
            Exit;
          end;
          if not WizardSilent then
          begin
            Answer := MsgBox(
              ExpandConstant('{cm:Wv2FailedTitle}') + #13#10 +
              GetExceptionMessage + #13#10#13#10 +
              ExpandConstant('{cm:Wv2ContinueAsk}'),
              mbConfirmation,
              MB_YESNO
            );
            Result := (Answer = IDYES);
          end
          else
          begin
            { Sessiz kurulumda çevrimdışı hatada kurulumu çökertme, devam et }
            Result := True;
          end;
        end;
      finally
        DownloadPage.Hide;
      end;
    end;
  end;
end;

procedure InstallDownloadedDependencies();
var
  TmpDir, Wv2Path: String;
  ResultCode: Integer;
begin
  TmpDir := ExpandConstant('{tmp}');
  Wv2Path := AddBackslash(TmpDir) + 'MicrosoftEdgeWebview2Setup.exe';
  if NeedWebView2 and FileExists(Wv2Path) then
  begin
    Exec(Wv2Path, '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  end;
end;

function SaveUtf8NoBom(const FilePath, Content: String): Boolean;
begin
  Result := SaveStringToFile(FilePath, Utf8Encode(Content), False);
end;

procedure WriteInitialSettingsAndManifest();
var
  DataDir, SettingsPath, ManifestDir, ManifestPath, FlagPath: String;
  LibDir, InstallDir, ExePath, UninstPath, TimestampStr: String;
  SettingsJson, ManifestJson: String;
begin
  DataDir := GetDataDir();
  LibDir := GetLibraryDir('');
  InstallDir := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  ExePath := AddBackslash(InstallDir) + '{#MyAppExeName}';
  UninstPath := ExpandConstant('{uninstallexe}');
  TimestampStr := GetDateTimeString('yyyy-mm-dd"T"hh:nn:ss', '-', ':');

  ForceDirectories(DataDir);
  ForceDirectories(LibDir);

  { Kurulu mod işaretçisi }
  FlagPath := AddBackslash(InstallDir) + 'installed_mode.flag';
  SaveUtf8NoBom(FlagPath, 'installed=1' + #13#10 + 'version={#MyAppVersion}' + #13#10);

  { İlk settings.json yazımı — mevcut settings.json varsa ASLA üzerine yazma }
  SettingsPath := AddBackslash(DataDir) + 'settings.json';
  if not FileExists(SettingsPath) then
  begin
    SettingsJson :=
      '{' + #13#10 +
      '  "library_dir": "' + EscapeJsonStr(LibDir) + '",' + #13#10 +
      '  "theme": "purple",' + #13#10 +
      '  "bg_style": "aurora"' + #13#10 +
      '}' + #13#10;
    SaveUtf8NoBom(SettingsPath, SettingsJson);
  end;

  { Revs Hub Manifest Kaydı: C:\ProgramData\Revs\installed\revs_novel_studio.json }
  ManifestDir := ExpandConstant('{commonappdata}\Revs\installed');
  ForceDirectories(ManifestDir);
  ManifestPath := GetManifestPath();
  ManifestJson :=
    '{' + #13#10 +
    '  "id": "revs_novel_studio",' + #13#10 +
    '  "name": "{#MyAppName}",' + #13#10 +
    '  "version": "{#MyAppVersion}",' + #13#10 +
    '  "install_dir": "' + EscapeJsonStr(InstallDir) + '",' + #13#10 +
    '  "exe_path": "' + EscapeJsonStr(ExePath) + '",' + #13#10 +
    '  "uninstaller_path": "' + EscapeJsonStr(UninstPath) + '",' + #13#10 +
    '  "silent_uninstall_args": "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART",' + #13#10 +
    '  "data_dir": "' + EscapeJsonStr(DataDir) + '",' + #13#10 +
    '  "library_dir": "' + EscapeJsonStr(LibDir) + '",' + #13#10 +
    '  "installed_at": "' + TimestampStr + '"' + #13#10 +
    '}' + #13#10;
  SaveUtf8NoBom(ManifestPath, ManifestJson);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    InstallDownloadedDependencies();
    WriteInitialSettingsAndManifest();
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ManifestPath, DataDir: String;
  KeepDataAnswer: Integer;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    { 1. Revs Hub manifest dosyasını kaldır }
    ManifestPath := GetManifestPath();
    if FileExists(ManifestPath) then
      DeleteFile(ManifestPath);

    { 2. Kullanıcı verileri (ayarlar & noveller) — sessiz kaldırmada varsayılan olarak KORUNUR }
    DataDir := GetDataDir();
    if not UninstallSilent then
    begin
      KeepDataAnswer := MsgBox(
        'İndirilen noveller ve ayarlar korunsun mu?' + #13#10#13#10 +
        'EVET: Novel kütüphaneniz ve ayarlarınız güvende kalır (Önerilen).' + #13#10 +
        'HAYIR: C:\ProgramData\Revs\NovelStudio içindeki ayar ve önbellek verileri silinir (indirilen novel dosyalarınız silinmez).',
        mbConfirmation,
        MB_YESNO
      );
      if KeepDataAnswer = IDNO then
      begin
        DelTree(DataDir, True, True, True);
      end;
    end;
  end;
end;
