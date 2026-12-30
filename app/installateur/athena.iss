; Installateur Windows d'Athena (Inno Setup 6).
; Fabriqué par GitHub à chaque version (.github/workflows/installateur.yml), ou à la main avec installateur\construire.ps1.
; Les chemins supposent la forme du DÉPÔT PUBLIC : <racine>\Athena.bat, <racine>\README.md, <racine>\app\engine.py…
; Le travail (Python, Ollama, Whisper, Kokoro, Vosk, Silero, venv, modèle) est fait par app\installer.ps1, déjà utilisé par Installer.bat :
; ici il est lancé sans fenêtre (-PourExe) et ses lignes « @@ETAPE|… », « @@LIGNE|… », « @@ITEM|… », « @@PCT|… », « @@ERREUR|… »
; sont affichées dans l'installateur : une ligne par élément avec sa barre, et le détail de tous les messages (bouton « Afficher les détails »).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef Src
  #define Src AddBackslash(SourcePath) + "..\.."
#endif
#ifndef Sortie
  #define Sortie AddBackslash(SourcePath) + "sortie"
#endif

[Setup]
; Ne JAMAIS changer AppId : c'est lui qui permet à une nouvelle version de remplacer l'ancienne (et à Windows de la désinstaller).
AppId={{6F2B9C41-8E3D-4A57-B0D2-7C1E5A9F3B68}
AppName=Athena
AppVersion={#AppVersion}
AppVerName=Athena {#AppVersion}
AppPublisher=Athena
AppPublisherURL=https://github.com/intoxzone/athena-assistant-vocal
AppSupportURL=https://github.com/intoxzone/athena-assistant-vocal/issues
AppUpdatesURL=https://github.com/intoxzone/athena-assistant-vocal/releases
VersionInfoVersion={#AppVersion}
VersionInfoDescription=Installateur d'Athena, assistant local vocal et écrit
; C:\Athena : aucun accent possible dans le chemin et pas besoin d'administrateur.
DefaultDirName=C:\Athena
UsePreviousAppDir=yes
DirExistsWarning=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
AppMutex=Athena-assistant-local
CloseApplications=no
OutputDir={#Sortie}
OutputBaseFilename=Athena-Setup-{#AppVersion}
SetupIconFile={#Src}\app\assets\athena-qt.ico
UninstallDisplayIcon={app}\app\assets\athena-qt.ico
UninstallDisplayName=Athena
LicenseFile={#Src}\LICENSE
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
fr.WelcomeLabel2=Athena est un assistant vocal et écrit qui fonctionne entièrement sur ton PC.%n%nL'installation télécharge environ 1 Go de composants (voix, reconnaissance de la parole, Python), puis le modèle de langage (3 à 10 Go). Compte de 10 à 40 minutes selon ta connexion.%n%nCe qui est déjà installé n'est pas retéléchargé.
fr.UninstallAppRunningError=Athena est ouverte.%n%nFerme-la (croix de sa fenêtre), puis clique sur OK pour continuer, ou sur Annuler pour quitter.
fr.SetupAppRunningError=Athena est ouverte.%n%nFerme-la (croix de sa fenêtre), puis clique sur OK pour continuer, ou sur Annuler pour quitter.

[Tasks]
Name: "bureau"; Description: "Créer un raccourci « Athena » sur le Bureau"; Check: not SansRaccourcis

[Files]
; Le code. Les fichiers personnels (config.toml, athena.db…) ne sont jamais dans l'installateur : une mise à jour ne les touche pas.
Source: "{#Src}\app\*"; DestDir: "{app}\app"; Flags: ignoreversion recursesubdirs createallsubdirs; \
  Excludes: "\tests,\installateur,\Tester.bat,\pytest.ini,\requirements-dev.txt,__pycache__,*.pyc,.git*,\config.toml,\config.toml.*,athena.db*,*.json,*.migre,*.log,*.log.*,*.bak,*.bad*,\Private\*,MDP*,diagnostic.txt,mail_icon_*.png,thunderbird_icon.png"
Source: "{#Src}\Athena.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Src}\Diagnostic.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Src}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Src}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Src}\NOTICE"; DestDir: "{app}"; Flags: ignoreversion
; Copie à part, pour lire la mémoire de la carte graphique AVANT l'installation (conseil du modèle).
Source: "{#Src}\app\installer.ps1"; Flags: dontcopy

[Icons]
Name: "{autoprograms}\Athena"; Filename: "{app}\venv\Scripts\pythonw.exe"; Parameters: """{app}\app\Athena.pyw"""; \
  WorkingDir: "{app}\app"; IconFilename: "{app}\app\assets\athena-qt.ico"; Comment: "Athena, assistant local vocal et écrit"; Check: not SansRaccourcis
Name: "{autodesktop}\Athena"; Filename: "{app}\venv\Scripts\pythonw.exe"; Parameters: """{app}\app\Athena.pyw"""; \
  WorkingDir: "{app}\app"; IconFilename: "{app}\app\assets\athena-qt.ico"; Comment: "Athena, assistant local vocal et écrit"; Tasks: bureau

[Run]
Filename: "{app}\venv\Scripts\pythonw.exe"; Parameters: """{app}\app\Athena.pyw"""; WorkingDir: "{app}\app"; \
  Description: "Lancer Athena"; Flags: postinstall nowait skipifsilent; Check: VenvPresent

[UninstallDelete]
; Dossiers laissés vides par desinstaller.ps1 (s'ils contiennent encore quelque chose, ils restent).
Type: dirifempty; Name: "{app}\app"
Type: dirifempty; Name: "{app}"

[Code]
var
  PageModele: TInputOptionWizardPage;
  VramDixiemes: Integer;     // mémoire de la carte graphique, en dixièmes de Go (-1 = pas encore lue)
  Conseil: Integer;          // 0 = qwen3.5:9b conseillé, 1 = qwen3.5:4b conseillé
  Journal: String;
  Erreurs: String;
  NbErreurs: Integer;
  // Suivi de l'installation des composants : une ligne par élément (nom, barre, état) et les messages complets
  LigneIds: TArrayOfString;
  LigneNoms, LigneEtats: array of TNewStaticText;
  LigneBarres: array of TNewProgressBar;
  LigneFinies: array of Boolean;
  NbLignes, LigneCourante, PctCourant, ZoneHaut, PasLigne: Integer;
  DetailsMemo: TNewMemo;
  DetailsBouton: TNewButton;
  DetailsVisibles, SuiviActif: Boolean;

// Paramètres de la ligne de commande, pour les essais : /SANSRACCOURCIS=1 /SANSOLLAMA=1
function SansRaccourcis: Boolean;
begin
  Result := ExpandConstant('{param:SANSRACCOURCIS|0}') = '1';
end;

// Mise à jour lancée par Athena (onglet « À propos ») : /SILENT /RELANCER=1 = rouvrir Athena une fois tout installé.
function Relancer: Boolean;
begin
  Result := ExpandConstant('{param:RELANCER|0}') = '1';
end;

function SansOllama: Boolean;
begin
  Result := ExpandConstant('{param:SANSOLLAMA|0}') = '1';
end;

function VenvPresent: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\venv\Scripts\pythonw.exe'));
end;

function Powershell: String;
begin
  Result := ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe');
end;

// --- Mémoire de la carte graphique (lue par installer.ps1 -MemoireGraphique) ---------------------
procedure LireVram(const S: String; const Error, FirstLine: Boolean);
var V: String; P, Go, Dix: Integer;
begin
  if Pos('@@VRAM|', S) <> 1 then exit;
  V := Trim(Copy(S, 8, 20));
  P := Pos('.', V);
  if P > 0 then begin
    Go := StrToIntDef(Copy(V, 1, P - 1), 0);
    Dix := StrToIntDef(Copy(V, P + 1, 1), 0);
  end else begin
    Go := StrToIntDef(V, 0);
    Dix := 0;
  end;
  VramDixiemes := Go * 10 + Dix;
end;

procedure DetecterVram;
var R: Integer;
begin
  if VramDixiemes >= 0 then exit;
  VramDixiemes := 0;
  try
    ExtractTemporaryFile('installer.ps1');
    ExecAndLogOutput(Powershell, '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{tmp}\installer.ps1') + '" -MemoireGraphique',
      '', SW_HIDE, ewWaitUntilTerminated, R, @LireVram);
  except
    VramDixiemes := 0;
  end;
end;

function VramTexte: String;
begin
  Result := IntToStr(VramDixiemes div 10);
  if VramDixiemes mod 10 <> 0 then Result := Result + ',' + IntToStr(VramDixiemes mod 10);
end;

// --- Page « Modèle de langage » --------------------------------------------------------------
procedure InitializeWizard;
begin
  VramDixiemes := -1;
  Conseil := 0;
  PageModele := CreateInputOptionPage(wpSelectDir, 'Modèle de langage',
    'Quel modèle Athena doit-elle utiliser ?',
    'Tu pourras changer de modèle, ou télécharger l''autre, plus tard dans Athena (Réglages > Modèle).',
    True, False);
  PageModele.Add('qwen3.5:9b : plus fiable (~6,6 Go à télécharger, demande 8 Go de mémoire graphique)');
  PageModele.Add('qwen3.5:4b : plus rapide et plus léger (~3,3 Go), mais se trompe plus souvent');
  PageModele.Add('Les deux (~9,9 Go) : tu passes de l''un à l''autre dans Athena');
  PageModele.SelectedValueIndex := 0;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if DetailsBouton <> nil then DetailsBouton.Visible := SuiviActif and (CurPageID = wpInstalling);
  if (PageModele = nil) or (CurPageID <> PageModele.ID) or (VramDixiemes >= 0) then exit;
  WizardForm.NextButton.Enabled := False;
  PageModele.Description := 'Recherche de ta carte graphique…';
  DetecterVram;
  if VramDixiemes >= 75 then begin
    Conseil := 0;
    PageModele.Description := 'Ta carte graphique a ' + VramTexte + ' Go de mémoire : assez pour le modèle complet.'
  end else begin
    Conseil := 1;
    if VramDixiemes >= 10 then
      PageModele.Description := 'Ta carte graphique a ' + VramTexte + ' Go de mémoire : c''est peu pour le modèle complet, qui en demande 8.'
    else
      PageModele.Description := 'Je n''ai pas trouvé de carte graphique avec sa propre mémoire : les réponses seront lentes, le modèle léger est conseillé.';
  end;
  PageModele.Description := PageModele.Description + #13#10 + 'Tu pourras changer plus tard dans Athena (Réglages > Modèle).';
  PageModele.CheckListBox.ItemCaption[Conseil] := PageModele.CheckListBox.ItemCaption[Conseil] + ' (conseillé)';
  PageModele.SelectedValueIndex := Conseil;
  WizardForm.NextButton.Enabled := True;
end;

// Une installation existante garde son modèle (celui de config.toml) : la page est sautée.
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageModele <> nil) and (PageID = PageModele.ID) and FileExists(AddBackslash(WizardDirValue) + 'app\config.toml');
end;

// « Les deux » : Athena démarre avec le modèle conseillé pour la carte, l'autre est téléchargé en plus.
function ModeleChoisi(Index: Integer): String;
begin
  if Index = 2 then Index := Conseil;
  if Index = 1 then Result := 'qwen3.5:4b' else Result := 'qwen3.5:9b';
end;

function AutreModele: String;
begin
  if ModeleChoisi(2) = 'qwen3.5:9b' then Result := 'qwen3.5:4b' else Result := 'qwen3.5:9b';
end;

// --- Installation des composants (installer.ps1 -PourExe) ------------------------------------
procedure AjouterJournal(const S: String);
var L: TArrayOfString;
begin
  SetArrayLength(L, 1);
  L[0] := S;
  SaveStringsToUTF8File(Journal, L, True);
end;

// Couleurs (TColor = bleu, vert, rouge) : vert « installé », orange d'Athena « en cours », rouge « erreur ».
const
  CouleurVert = $00327D2E;
  CouleurOrange = $000D5AF5;
  CouleurRouge = $002828C6;

// Pendant qu'il attend installer.ps1, Inno Setup désactive sa fenêtre : elle ne réagirait à aucun clic.
// Réactivée à chaque message reçu, pour que le bouton « Afficher les détails » marche (Annuler reste grisé).
function EnableWindow(hWnd: HWND; bEnable: BOOL): BOOL; external 'EnableWindow@user32.dll stdcall';

// Premier champ de S (jusqu'au prochain « | »), retiré de S.
function Couper(var S: String): String;
var P: Integer;
begin
  P := Pos('|', S);
  if P = 0 then begin
    Result := S;
    S := '';
  end else begin
    Result := Copy(S, 1, P - 1);
    S := Copy(S, P + 1, MaxInt);
  end;
end;

// Taille en ko écrite en Mo (« 81 », « 2,5 ») ou en Go (« 1,2 »).
function Taille(Ko: Integer; EnGo: Boolean): String;
var Dix: Integer;
begin
  if EnGo then Dix := (Ko div 1024) * 10 div 1024 else Dix := Ko * 10 div 1024;
  if (not EnGo) and (Dix >= 100) then Result := IntToStr(Dix div 10)
  else Result := IntToStr(Dix div 10) + ',' + IntToStr(Dix mod 10);
end;

function ChercherLigne(const Id: String): Integer;
var I: Integer;
begin
  Result := -1;
  for I := 0 to NbLignes - 1 do
    if LigneIds[I] = Id then begin
      Result := I;
      exit;
    end;
end;

// Barre principale : avancée de toute la liste (éléments finis + pourcentage du téléchargement en cours).
procedure MajTotal;
var I, N: Integer;
begin
  if NbLignes = 0 then exit;
  N := 0;
  for I := 0 to NbLignes - 1 do
    if LigneFinies[I] then N := N + 100;
  if LigneCourante >= 0 then N := N + PctCourant;
  if WizardForm.ProgressGauge.Style <> npbstNormal then WizardForm.ProgressGauge.Style := npbstNormal;
  WizardForm.ProgressGauge.Max := NbLignes * 100;
  WizardForm.ProgressGauge.Position := N;
end;

procedure MajLigne(I: Integer; const Etat, Texte: String);
var B: TNewProgressBar; E: TNewStaticText;
begin
  B := LigneBarres[I];
  E := LigneEtats[I];
  B.State := npbsNormal;
  if Etat = 'cours' then begin
    LigneCourante := I;
    PctCourant := 0;
    B.Style := npbstMarquee;                      // pas de pourcentage tant qu'aucun téléchargement n'en donne
    if Texte <> '' then E.Caption := Texte else E.Caption := 'En cours…';
    E.Font.Color := CouleurOrange;
    LigneNoms[I].Font.Style := [fsBold];
    LigneFinies[I] := False;
  end else begin
    if LigneCourante = I then begin
      LigneCourante := -1;
      PctCourant := 0;
    end;
    LigneNoms[I].Font.Style := [];
    B.Style := npbstNormal;
    LigneFinies[I] := True;
    if Etat = 'ok' then begin
      B.Position := 100;
      E.Caption := 'Installé';
      E.Font.Color := CouleurVert;
    end else if Etat = 'passe' then begin
      B.Position := 100;
      E.Caption := 'Déjà présent';
      E.Font.Color := clGray;
    end else if Etat = 'erreur' then begin
      B.Position := 100;
      B.State := npbsError;
      E.Caption := 'Erreur (voir les détails)';
      E.Font.Color := CouleurRouge;
    end else if Etat = 'saute' then begin
      B.Position := 0;
      E.Caption := 'Sauté';
      E.Font.Color := clGray;
    end else begin
      B.Position := 0;
      E.Caption := 'En attente';
      E.Font.Color := clGray;
      LigneFinies[I] := False;
    end;
    if (Texte <> '') and (Etat <> 'attente') then E.Caption := Texte;
  end;
  MajTotal;
end;

procedure AjouterLigne(const Id, Nom: String);
var Page: TNewNotebookPage; Haut, W, LargeurNom, GaucheBarre, LargeurBarre, GaucheEtat: Integer;
begin
  if ChercherLigne(Id) >= 0 then exit;
  Page := WizardForm.InstallingPage;
  W := Page.Width;
  LargeurNom := W * 38 div 100;
  GaucheBarre := LargeurNom + ScaleX(8);
  LargeurBarre := W * 30 div 100;
  GaucheEtat := GaucheBarre + LargeurBarre + ScaleX(10);
  Haut := ZoneHaut + NbLignes * PasLigne;
  SetArrayLength(LigneIds, NbLignes + 1);
  SetArrayLength(LigneNoms, NbLignes + 1);
  SetArrayLength(LigneBarres, NbLignes + 1);
  SetArrayLength(LigneEtats, NbLignes + 1);
  SetArrayLength(LigneFinies, NbLignes + 1);
  LigneIds[NbLignes] := Id;
  LigneFinies[NbLignes] := False;

  LigneNoms[NbLignes] := TNewStaticText.Create(WizardForm);
  LigneNoms[NbLignes].Parent := Page;
  LigneNoms[NbLignes].AutoSize := False;
  LigneNoms[NbLignes].Left := 0;
  LigneNoms[NbLignes].Top := Haut;
  LigneNoms[NbLignes].Width := LargeurNom;
  LigneNoms[NbLignes].Height := PasLigne;
  LigneNoms[NbLignes].Caption := Nom;
  LigneNoms[NbLignes].Visible := not DetailsVisibles;

  LigneBarres[NbLignes] := TNewProgressBar.Create(WizardForm);
  LigneBarres[NbLignes].Parent := Page;
  LigneBarres[NbLignes].Left := GaucheBarre;
  LigneBarres[NbLignes].Top := Haut + ScaleY(2);
  LigneBarres[NbLignes].Width := LargeurBarre;
  LigneBarres[NbLignes].Height := ScaleY(11);
  LigneBarres[NbLignes].Min := 0;
  LigneBarres[NbLignes].Max := 100;
  LigneBarres[NbLignes].Visible := not DetailsVisibles;

  LigneEtats[NbLignes] := TNewStaticText.Create(WizardForm);
  LigneEtats[NbLignes].Parent := Page;
  LigneEtats[NbLignes].AutoSize := False;
  LigneEtats[NbLignes].Left := GaucheEtat;
  LigneEtats[NbLignes].Top := Haut;
  LigneEtats[NbLignes].Width := W - GaucheEtat;
  LigneEtats[NbLignes].Height := PasLigne;
  LigneEtats[NbLignes].Visible := not DetailsVisibles;

  NbLignes := NbLignes + 1;
  MajLigne(NbLignes - 1, 'attente', '');
end;

// Messages complets (ceux du journal), visibles avec « Afficher les détails ».
procedure AjouterDetail(const S: String);
begin
  if DetailsMemo = nil then exit;
  if DetailsMemo.Lines.Count >= 4000 then DetailsMemo.Lines.Delete(0);
  DetailsMemo.Lines.Add(S);
  if DetailsVisibles then SendMessage(DetailsMemo.Handle, $0115, 7, 0);     // WM_VSCROLL, SB_BOTTOM : toujours la dernière ligne
end;

procedure BasculerDetails(Sender: TObject);
var I: Integer;
begin
  DetailsVisibles := not DetailsVisibles;
  for I := 0 to NbLignes - 1 do begin
    LigneNoms[I].Visible := not DetailsVisibles;
    LigneBarres[I].Visible := not DetailsVisibles;
    LigneEtats[I].Visible := not DetailsVisibles;
  end;
  DetailsMemo.Visible := DetailsVisibles;
  if DetailsVisibles then begin
    DetailsBouton.Caption := 'Masquer les détails';
    SendMessage(DetailsMemo.Handle, $0115, 7, 0);
  end else
    DetailsBouton.Caption := 'Afficher les détails';
end;

procedure CreerSuivi;
var Page: TNewNotebookPage;
begin
  Page := WizardForm.InstallingPage;
  ZoneHaut := WizardForm.ProgressGauge.Top + WizardForm.ProgressGauge.Height + ScaleY(14);
  PasLigne := (Page.Height - ZoneHaut) div 12;           // 12 éléments au plus (avec deux modèles)
  if PasLigne > ScaleY(22) then PasLigne := ScaleY(22);
  if PasLigne < ScaleY(15) then PasLigne := ScaleY(15);
  NbLignes := 0;
  LigneCourante := -1;
  PctCourant := 0;
  DetailsVisibles := False;

  DetailsMemo := TNewMemo.Create(WizardForm);
  DetailsMemo.Parent := Page;
  DetailsMemo.Left := 0;
  DetailsMemo.Top := ZoneHaut;
  DetailsMemo.Width := Page.Width;
  DetailsMemo.Height := Page.Height - ZoneHaut;
  DetailsMemo.ReadOnly := True;
  DetailsMemo.ScrollBars := ssVertical;
  DetailsMemo.WordWrap := True;
  DetailsMemo.Font.Name := 'Consolas';
  DetailsMemo.Font.Size := 8;
  DetailsMemo.Visible := False;

  DetailsBouton := TNewButton.Create(WizardForm);
  DetailsBouton.Parent := WizardForm;
  DetailsBouton.Caption := 'Afficher les détails';
  DetailsBouton.Width := ScaleX(150);
  DetailsBouton.Height := WizardForm.CancelButton.Height;
  DetailsBouton.Top := WizardForm.CancelButton.Top;
  DetailsBouton.Left := WizardForm.ClientWidth - WizardForm.CancelButton.Left - WizardForm.CancelButton.Width;
  DetailsBouton.OnClick := @BasculerDetails;
  DetailsBouton.Visible := True;
  SuiviActif := True;
end;

procedure SuivreLigne(const S: String; const Error, FirstLine: Boolean);
var Reste, Id, Etat, Texte, Unite: String; I, Pct, Ko, KoTotal: Integer; EnGo: Boolean;
begin
  if SuiviActif then EnableWindow(WizardForm.Handle, True);
  if Pos('@@PCT|', S) = 1 then begin              // @@PCT|id|pourcent|ko reçus|ko en tout
    Reste := Copy(S, 7, MaxInt);
    Id := Couper(Reste);
    Pct := StrToIntDef(Couper(Reste), 0);
    Ko := StrToIntDef(Couper(Reste), 0);
    KoTotal := StrToIntDef(Couper(Reste), 0);
    I := ChercherLigne(Id);
    if I < 0 then exit;
    if LigneBarres[I].Style <> npbstNormal then LigneBarres[I].Style := npbstNormal;
    LigneBarres[I].Position := Pct;
    Texte := IntToStr(Pct) + ' %';
    if KoTotal > 0 then begin
      EnGo := KoTotal >= 1024000;
      if EnGo then Unite := ' Go' else Unite := ' Mo';
      Texte := Taille(Ko, EnGo) + ' / ' + Taille(KoTotal, EnGo) + Unite + ' · ' + Texte;
    end;
    LigneEtats[I].Caption := Texte;
    if I = LigneCourante then PctCourant := Pct;
    MajTotal;
    WizardForm.FilenameLabel.Caption := 'Téléchargement : ' + LigneNoms[I].Caption + ' (' + IntToStr(Pct) + ' %)';
    exit;                                   // ni dans le journal ni dans les détails : des centaines de lignes
  end;
  if Pos('@@LIGNE|', S) = 1 then begin            // @@LIGNE|id|nom affiché
    Reste := Copy(S, 9, MaxInt);
    Id := Couper(Reste);
    AjouterLigne(Id, Reste);
    exit;
  end;
  if Pos('@@ITEM|', S) = 1 then begin             // @@ITEM|id|état|texte
    Reste := Copy(S, 8, MaxInt);
    Id := Couper(Reste);
    Etat := Couper(Reste);
    I := ChercherLigne(Id);
    if I >= 0 then MajLigne(I, Etat, Reste);
    exit;
  end;
  AjouterJournal(S);
  if Pos('@@ETAPE|', S) = 1 then begin
    WizardForm.StatusLabel.Caption := Copy(S, 9, MaxInt);
    WizardForm.FilenameLabel.Caption := '';
    if NbLignes = 0 then WizardForm.ProgressGauge.Style := npbstMarquee;
  end else if Pos('@@ERREUR|', S) = 1 then begin
    NbErreurs := NbErreurs + 1;
    if NbErreurs <= 6 then Erreurs := Erreurs + #13#10 + '- ' + Copy(S, 10, MaxInt);
  end else if Trim(S) <> '' then begin
    AjouterDetail(TrimRight(S));
    if Pos('==>', Trim(S)) <> 1 then WizardForm.FilenameLabel.Caption := Trim(S);
  end;
end;

procedure InstallerComposants;
var Args: String; R: Integer;
begin
  Journal := ExpandConstant('{app}\installation.log');
  AjouterJournal('');
  AjouterJournal('===== Installation d''Athena {#AppVersion} : ' + GetDateTimeString('dd/mm/yyyy hh:nn:ss', '/', ':') + ' =====');
  Args := '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\app\installer.ps1') + '" -PourExe';
  if SansOllama then
    Args := Args + ' -SansOllama'
  else if not FileExists(ExpandConstant('{app}\app\config.toml')) then begin
    Args := Args + ' -ModeleOllama ' + ModeleChoisi(PageModele.SelectedValueIndex);
    if PageModele.SelectedValueIndex = 2 then Args := Args + ' -ModeleEnPlus ' + AutreModele;
  end;
  Erreurs := '';
  NbErreurs := 0;
  CreerSuivi;
  WizardForm.StatusLabel.Caption := 'Préparation de l''installation…';
  WizardForm.FilenameLabel.Caption := '';
  WizardForm.ProgressGauge.Style := npbstMarquee;
  if not ExecAndLogOutput(Powershell, Args, ExpandConstant('{app}\app'), SW_HIDE, ewWaitUntilTerminated, R, @SuivreLigne) then
    R := -1;
  WizardForm.ProgressGauge.Style := npbstNormal;
  WizardForm.ProgressGauge.Position := WizardForm.ProgressGauge.Max;
  AjouterJournal('===== Fin (code ' + IntToStr(R) + ') =====');
  Log('installer.ps1 terminé, code ' + IntToStr(R));
  if R <> 0 then begin
    if NbErreurs > 6 then Erreurs := Erreurs + #13#10 + '- … et ' + IntToStr(NbErreurs - 6) + ' autre(s)';
    SuppressibleMsgBox('L''installation est incomplète.' + Erreurs + #13#10#13#10 +
      'Le détail est dans ' + Journal + '.' + #13#10 +
      'Relance l''installateur une fois le problème corrigé : ce qui est déjà téléchargé ne sera pas retéléchargé.',
      mbError, MB_OK, IDOK);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  R: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    InstallerComposants;
    // Après les composants (jamais pendant : pip pourrait remplacer des fichiers qu'Athena utilise).
    if Relancer and VenvPresent then
      Exec(ExpandConstant('{app}\venv\Scripts\pythonw.exe'), '"' + ExpandConstant('{app}\app\Athena.pyw') + '"',
           ExpandConstant('{app}\app'), SW_SHOWNORMAL, ewNoWait, R);
  end;
end;

// =============================================================================================
// Désinstallation (Paramètres > Applications) : choix, puis app\desinstaller.ps1 -PourExe sans fenêtre.
// Toujours retirés : le code, les composants téléchargés (venv, whisper, kokoro, vosk, silero), les raccourcis.
// En plus, seulement si la case est cochée : données, variables ATHENA_ de Windows, modèles, Ollama, Python.
// Désinstallation silencieuse (/VERYSILENT) : rien en plus, sauf /DONNEES=1 (réservé aux essais).
// =============================================================================================
var
  CaseDonnees, CaseVariables, CaseModeles, CaseOllama, CasePython: TNewCheckBox;
  ChoixDonnees, ChoixVariables, ChoixModeles, ChoixOllama, ChoixPython: Boolean;
  Restes: String;
  NbRestes: Integer;
  NoteAgenda: Boolean;

function NbVariablesAthena: Integer;
var Noms: TArrayOfString; I: Integer;
begin
  Result := 0;
  if RegGetValueNames(HKCU, 'Environment', Noms) then
    for I := 0 to GetArrayLength(Noms) - 1 do
      if Pos('ATHENA_', Uppercase(Noms[I])) = 1 then Result := Result + 1;
end;

function AjouterCase(Form: TSetupForm; var Y: Integer; const Texte, Detail: String): TNewCheckBox;
var Note: TNewStaticText;
begin
  Result := TNewCheckBox.Create(Form);
  Result.Parent := Form;
  Result.Left := ScaleX(24);
  Result.Top := Y;
  Result.Width := Form.ClientWidth - ScaleX(48);
  Result.Height := ScaleY(20);
  Result.Caption := Texte;
  Y := Y + ScaleY(21);
  if Detail <> '' then begin
    Note := TNewStaticText.Create(Form);
    Note.Parent := Form;
    Note.Left := ScaleX(42);
    Note.Top := Y;
    Note.Width := Form.ClientWidth - ScaleX(66);
    Note.Caption := Detail;
    Note.Font.Color := clGray;
    Y := Y + ScaleY(20);
  end;
  Y := Y + ScaleY(8);
end;

// Coche Ollama = coche aussi les modèles (ils partent avec lui).
procedure OllamaClic(Sender: TObject);
begin
  if CaseOllama.Checked then begin
    CaseModeles.Checked := True;
    CaseModeles.Enabled := False;
  end else
    CaseModeles.Enabled := True;
end;

function ChoixDesinstallation: Boolean;
var Form: TSetupForm; Intro: TNewStaticText; Bouton, Annuler: TNewButton; Y, Nb: Integer;
begin
  Form := CreateCustomForm(ScaleX(580), ScaleY(420), False, True);
  try
    Form.Caption := 'Désinstaller Athena';
    Form.Position := poScreenCenter;

    Intro := TNewStaticText.Create(Form);
    Intro.Parent := Form;
    Intro.Left := ScaleX(24);
    Intro.Top := ScaleY(18);
    Intro.Width := Form.ClientWidth - ScaleX(48);
    Intro.AutoSize := False;
    Intro.Height := ScaleY(56);
    Intro.WordWrap := True;
    Intro.Caption := 'Athena, ses composants téléchargés (voix, reconnaissance de la parole, Python d''Athena) et ses raccourcis vont être supprimés.' + #13#10#13#10 + 'Que veux-tu supprimer en plus ? Rien n''est coché : en cas de doute, laisse décoché.';

    Y := ScaleY(92);
    CaseDonnees := AjouterCase(Form, Y, 'Mes données', 'Réglages, discussions, rappels, routines, et les clés enregistrées dans Athena.');
    Nb := NbVariablesAthena;
    CaseVariables := AjouterCase(Form, Y, 'Mes anciennes clés enregistrées dans Windows (' + IntToStr(Nb) + ')', 'Variables ATHENA_… créées avec setx ou Configurer.bat.');
    CaseVariables.Enabled := Nb > 0;
    CaseModeles := AjouterCase(Form, Y, 'Les modèles de langage d''Athena (qwen3.5, plusieurs Go)', 'Ollama reste installé.');
    CaseOllama := AjouterCase(Form, Y, 'Ollama, avec tous ses modèles', 'Laisse décoché si un autre programme s''en sert.');
    CaseOllama.OnClick := @OllamaClic;
    CasePython := AjouterCase(Form, Y, 'Python 3.12', 'Laisse décoché en cas de doute : d''autres programmes peuvent s''en servir.');

    Bouton := TNewButton.Create(Form);
    Bouton.Parent := Form;
    Bouton.Caption := 'Désinstaller';
    Bouton.ModalResult := mrOk;
    Bouton.Default := True;
    Bouton.Width := ScaleX(110);
    Bouton.Height := ScaleY(26);
    Bouton.Top := Form.ClientHeight - ScaleY(44);
    Bouton.Left := Form.ClientWidth - ScaleX(24) - Bouton.Width * 2 - ScaleX(10);

    Annuler := TNewButton.Create(Form);
    Annuler.Parent := Form;
    Annuler.Caption := 'Annuler';
    Annuler.ModalResult := mrCancel;
    Annuler.Cancel := True;
    Annuler.Width := Bouton.Width;
    Annuler.Height := Bouton.Height;
    Annuler.Top := Bouton.Top;
    Annuler.Left := Form.ClientWidth - ScaleX(24) - Annuler.Width;

    Form.ActiveControl := Annuler;
    Result := Form.ShowModal = mrOk;
    if Result then begin
      ChoixDonnees := CaseDonnees.Checked;
      ChoixVariables := CaseVariables.Checked;
      ChoixModeles := CaseModeles.Checked;
      ChoixOllama := CaseOllama.Checked;
      ChoixPython := CasePython.Checked;
    end;
  finally
    Form.Free;
  end;
end;

function InitializeUninstall: Boolean;
begin
  ChoixDonnees := False; ChoixVariables := False; ChoixModeles := False; ChoixOllama := False; ChoixPython := False;
  if UninstallSilent then begin
    ChoixDonnees := ExpandConstant('{param:DONNEES|0}') = '1';
    Result := True;
  end else
    Result := ChoixDesinstallation;
end;

procedure SuivreDesinstallation(const S: String; const Error, FirstLine: Boolean);
begin
  Log(S);
  if Pos('@@ETAPE|', S) = 1 then
    UninstallProgressForm.StatusLabel.Caption := Copy(S, 9, MaxInt)
  else if Pos('@@RESTE|', S) = 1 then begin
    NbRestes := NbRestes + 1;
    if NbRestes <= 8 then Restes := Restes + #13#10 + '- ' + Copy(S, 9, MaxInt);
  end else if Pos('@@AGENDA|', S) = 1 then
    NoteAgenda := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var Args: String; R: Integer;
begin
  if CurUninstallStep = usUninstall then begin
    if not FileExists(ExpandConstant('{app}\app\desinstaller.ps1')) then exit;
    Args := '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\app\desinstaller.ps1') + '" -PourExe';
    if ChoixDonnees then Args := Args + ' -SupprimerDonnees';
    if ChoixVariables then Args := Args + ' -SupprimerVariables';
    if ChoixModeles then Args := Args + ' -SupprimerModeles';
    if ChoixOllama then Args := Args + ' -SupprimerOllama';
    if ChoixPython then Args := Args + ' -SupprimerPython';
    Restes := ''; NbRestes := 0; NoteAgenda := False;
    UninstallProgressForm.StatusLabel.Caption := 'Suppression des composants d''Athena…';
    if not ExecAndLogOutput(Powershell, Args, ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, R, @SuivreDesinstallation) then
      R := -1;
    Log('desinstaller.ps1 terminé, code ' + IntToStr(R));
  end else if CurUninstallStep = usPostUninstall then begin
    if NbRestes > 0 then begin
      if NbRestes > 8 then Restes := Restes + #13#10 + '- … et ' + IntToStr(NbRestes - 8) + ' autre(s)';
      SuppressibleMsgBox('Athena est désinstallée, sauf :' + Restes, mbInformation, MB_OK, IDOK);
    end;
    if NoteAgenda then
      SuppressibleMsgBox('Si tu avais connecté ton agenda Google, retire aussi l''accès côté Google :' + #13#10 + 'https://myaccount.google.com/permissions', mbInformation, MB_OK, IDOK);
  end;
end;
