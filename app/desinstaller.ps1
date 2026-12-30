<#
.SYNOPSIS
    Désinstalle Athena. Lancé par Desinstaller.bat, qui se trouve dans le dossier racine.

.DESCRIPTION
    Toujours supprimés : les dossiers créés par l'installateur (venv, whisper, whisper-cpu, kokoro, vosk, silero), le code et les raccourcis.
    Supprimés seulement si tu réponds oui : tes données (réglages, historique, rappels...), tes clés et mots de passe, le modèle de
    langage, Ollama, Python 3.12.
    Seuls des noms connus sont effacés : un fichier à toi, rangé dans le même dossier, reste en place.
    Si le code est un dépôt Git, il est gardé (il peut contenir du travail non envoyé).

.PARAMETER Simulation
    Pose les questions et montre ce qui serait supprimé, sans rien supprimer.

.PARAMETER PourExe
    Mode utilisé par le désinstallateur de Windows (installateur .exe) : aucune question, les choix viennent des paramètres
    -SupprimerDonnees, -SupprimerVariables, -SupprimerModeles, -SupprimerOllama, -SupprimerPython ; le code installé par l'.exe
    est retiré ensuite par le désinstallateur lui-même. Sortie en UTF-8 avec des lignes « @@ETAPE|… » et « @@RESTE|… ».
#>
[CmdletBinding()]
param(
    [switch]$Simulation,
    [switch]$PourExe,
    [switch]$SupprimerDonnees,
    [switch]$SupprimerVariables,
    [switch]$SupprimerModeles,
    [switch]$SupprimerOllama,
    [switch]$SupprimerPython
)

$ErrorActionPreference = 'Stop'
if ($PourExe) { [Console]::OutputEncoding = New-Object Text.UTF8Encoding($false) }     # le désinstallateur .exe lit cette sortie en UTF-8
$App    = $PSScriptRoot
$Racine = Split-Path -Parent $App
$Restes = New-Object System.Collections.Generic.List[string]

function Write-Etape([string]$Texte) { Write-Host ''; Write-Host "==> $Texte" -ForegroundColor Cyan; if ($PourExe) { Write-Host "@@ETAPE|$Texte" } }
function Write-Ok([string]$Texte)    { Write-Host "    [OK] $Texte" -ForegroundColor Green }
function Write-Info([string]$Texte)  { Write-Host "    $Texte" }
function Write-Echec([string]$Texte) { Write-Host "    [RESTE] $Texte" -ForegroundColor Yellow; if ($PourExe) { Write-Host "@@RESTE|$Texte" }; $script:Restes.Add($Texte) }
function Read-Oui([string]$Question) { return ((Read-Host "  $Question (o/N)") -match '^\s*(o|oui|y|yes)\s*$') }

# Fichiers et dossiers existants qui correspondent à ces noms (jokers permis), directement dans $Dossier.
function Get-Existants([string]$Dossier, [string[]]$Noms) {
    if (-not (Test-Path -LiteralPath $Dossier)) { return }
    Get-ChildItem -LiteralPath $Dossier -Force | Where-Object { $E = $_; @($Noms | Where-Object { $E.Name -like $_ }).Count -gt 0 } | ForEach-Object { $_.FullName }
}

# Un « lien » vers un autre dossier : on enlève le lien, jamais ce qu'il y a derrière.
function Test-Lien([string]$Chemin) { return [bool]([IO.File]::GetAttributes($Chemin) -band [IO.FileAttributes]::ReparsePoint) }

function Get-Taille([string[]]$Chemins) {
    $Total = 0
    foreach ($C in $Chemins) {
        if (Test-Lien $C) { continue }
        $Total += (Get-ChildItem -LiteralPath $C -Recurse -Force -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
    }
    if ($Total -ge 1GB) { return ('{0:N1} Go' -f ($Total / 1GB)) }
    return ('{0:N0} Mo' -f ($Total / 1MB))
}

function Remove-Element([string]$Chemin) {
    $Nom = $Chemin.Substring($Racine.TrimEnd('\').Length + 1)
    try {
        if ([IO.Directory]::Exists($Chemin)) { [IO.Directory]::Delete($Chemin, -not (Test-Lien $Chemin)) }     # .NET ne suit pas les liens
        else { [IO.File]::SetAttributes($Chemin, 'Normal'); [IO.File]::Delete($Chemin) }
        Write-Ok $Nom
    } catch { Write-Echec "$Nom : $($_.Exception.GetBaseException().Message)" }
}

function Remove-SiVide([string]$Dossier) {
    if ((Test-Path -LiteralPath $Dossier -PathType Container) -and -not (Get-ChildItem -LiteralPath $Dossier -Force)) {
        try { [IO.Directory]::Delete($Dossier, $false) } catch { }
    }
}

# Clés et mots de passe d'Athena : variables d'environnement de l'utilisateur dont le nom commence par ATHENA_. Les valeurs ne sont jamais affichées.
function Get-Secrets { return @((Get-Item 'HKCU:\Environment').Property | Where-Object { $_ -like 'ATHENA_*' } | Sort-Object) }
function Remove-Secret([string]$Nom) {
    [Environment]::SetEnvironmentVariable($Nom, $null, 'User')
    if ((Get-Item 'HKCU:\Environment').Property -contains $Nom) { Write-Echec "variable $Nom" } else { Write-Ok "variable $Nom" }
}

# Raccourcis du Bureau et du menu Démarrer qui mènent dans le dossier d'Athena.
function Get-Raccourcis {
    $Shell = New-Object -ComObject WScript.Shell
    $Debut = $Racine.TrimEnd('\') + '\'
    foreach ($D in [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) {
        if (-not $D -or -not (Test-Path -LiteralPath $D)) { continue }
        foreach ($L in Get-ChildItem -LiteralPath $D -Filter *.lnk -Recurse -Force -ErrorAction SilentlyContinue) {
            $R = $Shell.CreateShortcut($L.FullName)
            if ("$($R.TargetPath)".StartsWith($Debut, 'OrdinalIgnoreCase') -or "$($R.Arguments)".IndexOf($Debut, [StringComparison]::OrdinalIgnoreCase) -ge 0) { $L.FullName }
        }
    }
}

function Get-EnMarche {
    $Debut = $Racine.TrimEnd('\') + '\'
    # unins000 : le désinstallateur de Windows lui-même (installateur .exe), qui tourne depuis ce dossier.
    return @(Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($Debut, 'OrdinalIgnoreCase') -and $_.ProcessName -notmatch '^unins\d+$' })
}

# Modèle de langage indiqué dans config.toml, section [llm].
function Get-Modele {
    $F = Join-Path $App 'config.toml'
    if (Test-Path -LiteralPath $F) {
        $Section = ''
        foreach ($L in [IO.File]::ReadAllLines($F)) {
            if ($L -match '^\s*\[([^\]]+)\]') { $Section = $Matches[1] }
            elseif ($Section -eq 'llm' -and $L -match '^\s*modele\s*=\s*["'']([^"'']+)["'']') { return $Matches[1] }
        }
    }
    return 'qwen3.5:9b'
}

function Find-Ollama {
    $Cmd = Get-Command ollama.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    foreach ($P in $(if ($Cmd) { $Cmd.Source }), (Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'), (Join-Path $env:ProgramFiles 'Ollama\ollama.exe')) {
        if ($P -and (Test-Path -LiteralPath $P)) { return $P }
    }
}

# Retire les modèles de la liste qui sont installés (celui de config.toml et ceux proposés dans les réglages d'Athena) ; les autres sont ignorés.
function Remove-Modele([string[]]$Noms, [string]$Exe) {
    $Adresse = 'http://127.0.0.1:11434'
    $EnMarche = $false
    for ($i = 0; $i -lt 30; $i++) {
        try { Invoke-WebRequest -Uri $Adresse -UseBasicParsing -TimeoutSec 3 | Out-Null; $EnMarche = $true; break } catch { }
        if ($i -eq 0) { Start-Process -FilePath $Exe -ArgumentList 'serve' -WindowStyle Hidden }
        Start-Sleep -Milliseconds 700
    }
    if (-not $EnMarche) { Write-Echec "modèles $($Noms -join ', ') : Ollama ne répond pas. Plus tard : ollama rm <nom du modèle>"; return }
    $Installes = $Noms
    try { $Installes = @((Invoke-RestMethod -Uri "$Adresse/api/tags" -TimeoutSec 15).models | ForEach-Object { $_.name }) } catch { }
    foreach ($Nom in $Noms) {
        if ($Installes -notcontains $Nom -and $Installes -notcontains "${Nom}:latest") { continue }
        try {
            Invoke-RestMethod -Method Delete -Uri "$Adresse/api/delete" -ContentType 'application/json' -Body (@{ model = $Nom } | ConvertTo-Json) -TimeoutSec 60 | Out-Null
            Write-Ok "modèle $Nom"
        } catch { Write-Echec "modèle $Nom : $($_.Exception.Message)" }
    }
}

function Uninstall-Programme([string]$Id, [string]$Nom) {
    $Winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $Winget) { Write-Echec "$Nom : winget est introuvable. Désinstalle-le dans Paramètres > Applications."; return }
    & $Winget.Source uninstall --id $Id -e --silent --accept-source-agreements
    if ($LASTEXITCODE -eq 0) { Write-Ok $Nom } else { Write-Echec "$Nom : désinstalle-le dans Paramètres > Applications." }
}

# --- Vérifications -----------------------------------------------------------------------------
Write-Host ''
Write-Host ('Désinstallation d''Athena' + $(if ($Simulation) { ' (SIMULATION : rien ne sera supprimé)' })) -ForegroundColor White
Write-Host "Dossier : $Racine"
if (-not (Test-Path (Join-Path $App 'engine.py')) -or -not (Test-Path (Join-Path $App 'installer.ps1'))) {
    Write-Host 'Ce dossier n''est pas celui d''Athena : rien n''a été supprimé.' -ForegroundColor Red
    exit 1
}
if ($PourExe -and (Get-EnMarche).Count -gt 0) {
    Write-Host "@@RESTE|Athena est encore ouverte ($((Get-EnMarche | ForEach-Object { $_.ProcessName } | Sort-Object -Unique) -join ', ')) : rien n'a été supprimé."
    exit 2
}
if (-not $Simulation -and -not $PourExe) {
    for ($Essai = 0; $Essai -lt 3 -and (Get-EnMarche).Count -gt 0; $Essai++) {
        Write-Host ''
        Write-Host "  Athena est encore ouverte ($((Get-EnMarche | ForEach-Object { $_.ProcessName } | Sort-Object -Unique) -join ', '))." -ForegroundColor Yellow
        Read-Host '  Ferme-la, puis appuie sur Entrée' | Out-Null
    }
    if ((Get-EnMarche).Count -gt 0) { Write-Host 'Athena est toujours ouverte : rien n''a été supprimé.' -ForegroundColor Red; exit 1 }
}

# --- Ce qui existe -----------------------------------------------------------------------------
$Depot    = (Test-Path (Join-Path $App '.git')) -or (Test-Path (Join-Path $Racine '.git'))
$Dossiers = @(Get-Existants $Racine @('venv', 'whisper', 'whisper-cpu', 'kokoro', 'vosk', 'silero'))
$Donnees  = @(Get-Existants $App @('config.toml', 'config.toml.*', 'prefs.json*', 'history.json*', 'reminders.json*', 'routines.json*', 'usage.json*', 'veille_vue.json*', 'agenda_token.json*', 'athena.db*'))
$Code     = @()
if ($PourExe) {
    # Le désinstallateur de Windows retire lui-même le code qu'il a installé : ici seulement ce qu'Athena a créé à côté.
    $Code += Get-Existants $App @('__pycache__', '.pytest_cache', 'athena.log*', 'thunderbird_icon.png', 'mail_icon_*.png')
    $Code += Get-Existants $Racine @('diagnostic.txt', 'athena.log*', 'installation.log')
} elseif (-not $Depot) {
    $Code += Get-Existants $App @('*.py', '*.pyw', '*.ps1', '*.bat', 'requirements.txt', 'requirements-dev.txt', 'pytest.ini', 'tests', '.pytest_cache', 'config.exemple.toml', '.gitignore', 'assets', '__pycache__', 'athena.log*', 'thunderbird_icon.png', 'mail_icon_*.png', 'Athena.lnk')
    $Code += Get-Existants (Join-Path $Racine 'docs\captures') @('Athena*.png')
    $Code += Get-Existants (Join-Path $Racine 'docs') @('logo.png')
    $Code += Get-Existants $Racine @('Installer.bat', 'Configurer.bat', 'Athena.bat', 'Desinstaller.bat', 'Diagnostic.bat', 'diagnostic.txt', 'athena.log*',
                                     'install.sh', 'Athena.sh', 'Diagnostic.sh', 'desinstaller.sh', 'LISEZMOI-LINUX.txt')      # le ZIP contient aussi la version Linux
    $Lisez = Join-Path $Racine 'README.md'
    if ((Test-Path -LiteralPath $Lisez) -and @(Get-Content -LiteralPath $Lisez -TotalCount 20 -Encoding UTF8 | Where-Object { $_ -match '^#\s*Athena(\s|$)' }).Count -gt 0) {      # sinon, ce README n'est pas le nôtre
        $Code += Get-Existants $Racine @('README.md', 'LICENSE', 'NOTICE', '.gitignore', '.gitattributes', '.github')
    }
}
$Raccourcis = @(Get-Raccourcis)
$Secrets    = @(Get-Secrets)
$Ollama     = Find-Ollama
$Modele     = Get-Modele
$Modeles    = @(@($Modele, 'qwen3.5:9b', 'qwen3.5:4b') | Select-Object -Unique)     # celui de config.toml + ceux des réglages d'Athena

# --- Questions ---------------------------------------------------------------------------------
Write-Etape 'Que veux-tu supprimer en plus d''Athena ?'
Write-Info 'Entrée = non, on garde.'
Write-Host ''
$OterDonnees = $false; $OterSecrets = $false; $OterModele = $false; $OterOllama = $false; $OterPython = $false
if ($PourExe) {
    $OterDonnees = [bool]$SupprimerDonnees -and $Donnees.Count -gt 0
    $OterSecrets = [bool]$SupprimerVariables -and $Secrets.Count -gt 0
    $OterOllama  = [bool]$SupprimerOllama -and [bool]$Ollama
    $OterModele  = ($OterOllama -or [bool]$SupprimerModeles) -and [bool]$Ollama
    $OterPython  = [bool]$SupprimerPython
} else {
if ($Donnees.Count -gt 0) { $OterDonnees = Read-Oui 'Tes réglages, discussions et rappels ?' }
if ($Secrets.Count -gt 0) { $OterSecrets = Read-Oui "Tes $($Secrets.Count) clés et mots de passe enregistrés pour Athena (Brave, Tavily, mails...) ?" }
if ($Ollama) {
    $OterOllama = Read-Oui 'Ollama, avec tous ses modèles ? (non si un autre programme s''en sert)'
    $OterModele = $OterOllama -or (Read-Oui "Seulement les modèles de langage d'Athena ($($Modeles -join ', ') : ceux qui sont installés, plusieurs Go) ?")
}
$OterPython = Read-Oui 'Python 3.12 ? (non si tu as un doute : d''autres programmes peuvent s''en servir)'
}

# --- Récapitulatif et confirmation ---------------------------------------------------------------
Write-Etape 'Ce qui va être supprimé'
if ($Dossiers.Count -gt 0) { Write-Info "Dossiers   : $(($Dossiers | Split-Path -Leaf) -join ', ') ($(Get-Taille $Dossiers))" }
if ($Code.Count -gt 0)     { Write-Info "Code       : le contenu de app et les fichiers de lancement ($($Code.Count) éléments)" }
foreach ($R in $Raccourcis) { Write-Info "Raccourci  : $R" }
if ($OterDonnees) { Write-Info "Données    : $(($Donnees | Split-Path -Leaf) -join ', ')" }
if ($OterSecrets) { Write-Info "Clés       : $($Secrets -join ', ')" }
if ($OterModele)  { Write-Info "Modèles    : $($Modeles -join ', ') (ceux qui sont installés)" }
if ($OterOllama)  { Write-Info 'Programme  : Ollama' }
if ($OterPython)  { Write-Info 'Programme  : Python 3.12' }
Write-Etape 'Ce qui est gardé'
if ($Depot) { Write-Host '    Le code : c''est un dépôt Git, il peut contenir du travail non envoyé. Supprime-le à la main si tu veux.' -ForegroundColor Yellow }
if ($Donnees.Count -gt 0 -and -not $OterDonnees) { Write-Info "Tes données, dans $App" }
if ($Secrets.Count -gt 0 -and -not $OterSecrets) { Write-Info 'Tes clés et mots de passe (variables Windows ATHENA_...)' }
if ($Ollama -and -not $OterOllama) { Write-Info ('Ollama' + $(if (-not $OterModele) { " et les modèles d'Athena" })) }
if (-not $OterPython) { Write-Info 'Python 3.12, s''il est installé' }
Write-Info 'Les composants Visual C++ de Microsoft (d''autres programmes s''en servent)'
Write-Info 'Tout autre fichier que tu aurais rangé dans ce dossier'

Write-Host ''
if ($Simulation) { Write-Host 'Simulation terminée : rien n''a été supprimé.' -ForegroundColor Green; exit 0 }
if (-not $PourExe) { Write-Host '  Cette suppression est définitive (pas de passage par la corbeille).' -ForegroundColor Yellow }
if (-not $PourExe -and "$(Read-Host '  Tape SUPPRIMER pour confirmer, ou Entrée pour annuler')".Trim() -ne 'SUPPRIMER') {
    Write-Host 'Annulé : rien n''a été supprimé.' -ForegroundColor Green
    exit 0
}

# --- Suppression -------------------------------------------------------------------------------
Write-Etape 'Suppression'
Set-Location $env:SystemRoot                               # Windows refuse de supprimer le dossier où l'on se trouve
foreach ($C in $Dossiers) { Remove-Element $C }
foreach ($R in $Raccourcis) { try { [IO.File]::Delete($R); Write-Ok "raccourci $(Split-Path -Leaf $R)" } catch { Write-Echec "raccourci $R" } }
if ($OterSecrets) { foreach ($S in $Secrets) { Remove-Secret $S } }
if ($OterModele) { Remove-Modele $Modeles $Ollama }
if ($OterOllama) { Uninstall-Programme 'Ollama.Ollama' 'Ollama' }
if ($OterPython) { Uninstall-Programme 'Python.Python.3.12' 'Python 3.12' }
# L'accès à l'agenda Google était dans agenda_token.json, il est maintenant (chiffré) dans athena.db.
$Jeton = $OterDonnees -and @($Donnees | Where-Object { $_ -like '*agenda_token.json' -or $_ -like '*athena.db' }).Count -gt 0
if ($OterDonnees) { foreach ($C in $Donnees) { Remove-Element $C } }
foreach ($C in $Code) { Remove-Element $C }                # le code en dernier : si la fenêtre est fermée avant, on peut relancer
# LOCALAPPDATA et pas TEMP : avec un nom de session accentué, TEMP est un chemin abrégé (NOM~1) que PowerShell ne sait pas toujours suivre.
$Temp = Join-Path $env:LOCALAPPDATA 'Temp'
# Données de prononciation copiées par Athena quand son dossier contient un accent.
foreach ($E in Get-ChildItem (Join-Path $env:ProgramData 'Athena') -Filter 'espeak-*' -Directory -ErrorAction SilentlyContinue) {
    try { [IO.Directory]::Delete($E.FullName, $true); Write-Ok 'données de prononciation' } catch { Write-Echec "$($E.FullName) : $($_.Exception.GetBaseException().Message)" }
}
Remove-SiVide (Join-Path $env:ProgramData 'Athena')
foreach ($T in (Join-Path $Temp 'athena-installation'), (Join-Path $Temp 'athena_whisper_server.log')) {
    if (Test-Path $T) { Remove-Item $T -Recurse -Force -ErrorAction SilentlyContinue }
}
if (-not $Depot -and -not $PourExe) {      # .exe : le désinstallateur de Windows retire ensuite ses fichiers, puis les dossiers vides
    foreach ($D in (Join-Path $Racine 'docs\captures'), (Join-Path $Racine 'docs'), $App) { Remove-SiVide $D }
    if ([IO.Path]::GetPathRoot($Racine) -ne $Racine) { Remove-SiVide $Racine }
}

Write-Host ''
if ($Restes.Count -eq 0) { Write-Host 'Athena est désinstallée.' -ForegroundColor Green }
else {
    Write-Host "Athena est désinstallée, sauf $($Restes.Count) élément(s) :" -ForegroundColor Yellow
    foreach ($R in $Restes) { Write-Host "  - $R" -ForegroundColor Yellow }
}
if ($Jeton) {
    Write-Host 'Si tu avais connecté ton agenda Google, retire aussi l''accès côté Google : https://myaccount.google.com/permissions'
    if ($PourExe) { Write-Host '@@AGENDA|' }
}
if (Test-Path -LiteralPath $Racine) { Write-Host "Il reste des fichiers dans $Racine." }
exit $(if ($Restes.Count -eq 0) { 0 } else { 1 })
