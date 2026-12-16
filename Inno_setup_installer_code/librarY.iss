 
#define MyAppName "librarY"
#define MyAppVersion "0.1.6.7"
#define MyAppPublisher "Yashwith L."
#define MyAppURL "https://github.com/lyashwith/librarY"
#define MyAppExeName "librarY.exe"

[Setup]
AppId={{A82B91C4-1234-4567-8901-ABCDEF123456}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}

DefaultDirName={localappdata}\Programs\librarY
DefaultGroupName=librarY
DisableProgramGroupPage=yes

UninstallDisplayIcon={app}\{#MyAppExeName}
SetupIconFile=C:\Users\lyash\librarY\Program(py)\ui\pengu-mas.ico

LicenseFile=C:\Users\lyash\librarY\LICENSE

OutputDir=Output
OutputBaseFilename=librarY_Setup

Compression=lzma
SolidCompression=yes
WizardStyle=modern

ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"

[Files]
Source: "C:\Users\lyash\librarY\Program(py)\ui\dist\librarY.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "C:\Users\lyash\librarY\LICENSE"; DestDir: "{app}"; DestName: "LICENSE"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\librarY"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\librarY"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Code]

var
  ProjectPage: TWizardPage;
  ProjectTitle: TNewStaticText;
  ProjectDescription: TNewStaticText;
  TeamHeading: TNewStaticText;
  TeamMembers: TNewStaticText;
  DisclaimerHeading: TNewStaticText;
  DisclaimerText: TNewStaticText;
  GitHubButton: TNewButton;

procedure GitHubButtonClick(Sender: TObject);
var
  ErrorCode: Integer;
begin
  if not ShellExec(
    'open',
    'https://github.com/lyashwith/librarY',
    '',
    '',
    SW_SHOWNORMAL,
    ewNoWait,
    ErrorCode
  ) then
  begin
    MsgBox(
      'Unable to open GitHub. Visit:' + #13#10 +
      'https://github.com/lyashwith/librarY',
      mbInformation,
      MB_OK
    );
  end;
end;

procedure InitializeWizard();
begin
  ProjectPage := CreateCustomPage(
    wpWelcome,
    'About the Project',
    'Project information, contributors and acknowledgements'
  );

  { Project title }
  ProjectTitle := TNewStaticText.Create(ProjectPage);
  ProjectTitle.Parent := ProjectPage.Surface;
  ProjectTitle.Caption := 'librarY - Library Visitor Management System';
  ProjectTitle.Left := ScaleX(0);
  ProjectTitle.Top := ScaleY(4);
  ProjectTitle.Width := ProjectPage.SurfaceWidth;
  ProjectTitle.Height := ScaleY(22);
  ProjectTitle.Font.Style := [fsBold];
  ProjectTitle.Font.Size := 11;

  { Project description }
  ProjectDescription := TNewStaticText.Create(ProjectPage);
  ProjectDescription.Parent := ProjectPage.Surface;
  ProjectDescription.Caption :=
    'An academic Project-Based Learning (PBL) project.' + #13#10 +
    'A digital library visitor register using NFC, ESP32 and a Python desktop application.';
  ProjectDescription.Left := ScaleX(0);
  ProjectDescription.Top := ScaleY(30);
  ProjectDescription.Width := ProjectPage.SurfaceWidth;
  ProjectDescription.Height := ScaleY(36);
  ProjectDescription.WordWrap := True;

  { Team heading }
  TeamHeading := TNewStaticText.Create(ProjectPage);
  TeamHeading.Parent := ProjectPage.Surface;
  TeamHeading.Caption := 'PROJECT TEAM';
  TeamHeading.Left := ScaleX(0);
  TeamHeading.Top := ScaleY(72);
  TeamHeading.Width := ProjectPage.SurfaceWidth;
  TeamHeading.Height := ScaleY(18);
  TeamHeading.Font.Style := [fsBold];

  { Team members }
  TeamMembers := TNewStaticText.Create(ProjectPage);
  TeamMembers.Parent := ProjectPage.Surface;
  TeamMembers.Caption :=
    'Yashwith L.' + #13#10 +
    'Yashmith Shetty' + #13#10 +
    'Vikas C R' + #13#10 +
    'Tanmai Prasad' + #13#10 +
    'Vaibhav H Poojary';
  TeamMembers.Left := ScaleX(0);
  TeamMembers.Top := ScaleY(92);
  TeamMembers.Width := ProjectPage.SurfaceWidth;
  TeamMembers.Height := ScaleY(75);

  { Disclaimer heading }
  DisclaimerHeading := TNewStaticText.Create(ProjectPage);
  DisclaimerHeading.Parent := ProjectPage.Surface;
  DisclaimerHeading.Caption := 'ACADEMIC DISCLAIMER';
  DisclaimerHeading.Left := ScaleX(0);
  DisclaimerHeading.Top := ScaleY(173);
  DisclaimerHeading.Width := ProjectPage.SurfaceWidth;
  DisclaimerHeading.Height := ScaleY(18);
  DisclaimerHeading.Font.Style := [fsBold];

  { Disclaimer text }
  DisclaimerText := TNewStaticText.Create(ProjectPage);
  DisclaimerText.Parent := ProjectPage.Surface;
  DisclaimerText.Caption :=
    'This software is developed as part of an academic PBL project. ' +
    'It is provided "as is", without warranties of any kind, to the extent permitted by law. ' +
    'The development team makes no guarantees regarding uninterrupted operation or error-free records. ' +
    'Users should independently verify attendance records and maintain backups. ' +
    'To the extent permitted by applicable law, the contributors disclaim liability ' +
    'for damages arising from the use or inability to use this software.';
  DisclaimerText.Left := ScaleX(0);
  DisclaimerText.Top := ScaleY(195);
  DisclaimerText.Width := ProjectPage.SurfaceWidth;
  DisclaimerText.Height := ScaleY(78);
  DisclaimerText.WordWrap := True;

  { GitHub button }
  GitHubButton := TNewButton.Create(ProjectPage);
  GitHubButton.Parent := ProjectPage.Surface;
  GitHubButton.Caption := 'Visit GitHub Repository';
  GitHubButton.Left := ScaleX(0);
  GitHubButton.Top := ScaleY(278);
  GitHubButton.Width := ScaleX(180);
  GitHubButton.Height := ScaleY(27);
  GitHubButton.OnClick := @GitHubButtonClick;
end;
