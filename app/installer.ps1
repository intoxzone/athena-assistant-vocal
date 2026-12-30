<#
.SYNOPSIS
    Installe Athena : Python 3.12, Ollama, les composants Visual C++ (avec winget), puis Whisper, Kokoro, Vosk, Silero, l'environnement Python et le modèle Ollama.

.DESCRIPTION
    Lancé par Installer.bat, qui se trouve dans le dossier racine. Le script crée, dans ce dossier racine (le PARENT de « app »),
    l'arborescence attendue par Athena :

        Athena\
        ├─ Installer.bat, Configurer.bat, Athena.bat, Desinstaller.bat
        ├─ app\            ← le code (là où se trouve ce script)
        ├─ venv\           ← environnement Python 3.12
        ├─ whisper\        ← ggml-small-q5_1.bin (+ whisper-cli.exe, repli)
        ├─ whisper-cpu\    ← whisper-server.exe et ses DLL
        ├─ kokoro\         ← kokoro-v1.0.onnx et voices-v1.0.bin
        ├─ vosk\           ← vosk-model-small-fr-0.22\
        └─ silero\         ← silero_vad.onnx

    Le script peut être relancé sans risque : ce qui est déjà installé est sauté.
    Environ 900 Mo à télécharger (sans compter le modèle Ollama, 3,3 ou 6,6 Go).

.PARAMETER SansPython
    N'installe pas Python, ne crée pas le venv et n'installe pas les dépendances Python.

.PARAMETER SansOllama
    N'installe pas Ollama et ne télécharge pas le modèle de langage.

.PARAMETER SansQuestions
    Ne pose pas les questions de configuration (recherche web, micro et sortie audio). Configurer.bat les pose plus tard.

.PARAMETER SansRaccourcis
    Ne crée pas les raccourcis « Athena » sur le Bureau et dans le menu Démarrer.

.PARAMETER Forcer
    Retélécharge tout, même ce qui est déjà présent.

.PARAMETER ModeleOllama
    Modèle à récupérer avec « ollama pull ». Par défaut : celui de config.toml s'il existe déjà ; sinon une question : qwen3.5:9b
    conseillé avec 8 Go de mémoire graphique ou plus, qwen3.5:4b en dessous.

.PARAMETER ModeleEnPlus
    Deuxième modèle à télécharger en plus de -ModeleOllama (choix « les deux » de l'installateur .exe).

.PARAMETER PourExe
    Mode utilisé par l'installateur Athena-Setup.exe : aucune question, pas de raccourcis (l'installateur les crée), sortie en UTF-8
    avec des lignes « @@ETAPE|… », « @@LIGNE|… », « @@ITEM|… », « @@PCT|… » et « @@ERREUR|… » qu'il affiche dans sa fenêtre.

.PARAMETER MemoireGraphique
    Écrit seulement « @@VRAM|n » (mémoire de la plus grosse carte graphique, en Go) puis s'arrête. Utilisé par l'installateur .exe.

.PARAMETER VersionWhisper
    Version de whisper.cpp à installer, par exemple « v1.8.2 ». Par défaut : v1.9.2, la version testée avec Athena.
    Les versions 1.9.3 et suivantes ne publient plus de binaires Windows : « latest » ne marche donc plus.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\installer.ps1

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\installer.ps1 -SansOllama
#>
[CmdletBinding()]
param(
    [switch]$SansPython,
    [switch]$SansOllama,
    [switch]$SansQuestions,
    [switch]$SansRaccourcis,
    [switch]$Forcer,
    [string]$ModeleOllama   = '',
    [string]$ModeleEnPlus   = '',
    [switch]$PourExe,
    [switch]$MemoireGraphique,
    [string]$VersionWhisper = 'v1.9.2'
)

$ErrorActionPreference = 'Stop'
$ProgressPreference    = 'SilentlyContinue'   # la barre de progression d'Invoke-WebRequest ralentit énormément PowerShell 5.1
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
if ($PourExe -or $MemoireGraphique) {
    [Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)   # l'installateur .exe lit cette sortie en UTF-8 (sinon les accents sont perdus)
}
if ($PourExe) {
    $SansQuestions  = $true     # la configuration se fait ensuite dans Athena (accueil, Réglages > Clés et services)
    $SansRaccourcis = $true     # l'installateur .exe crée lui-même les raccourcis (et les retire à la désinstallation)
}

# --- Adresses de téléchargement ---------------------------------------------------------------
if ($VersionWhisper -eq 'latest') {
    $UrlWhisperBin = 'https://github.com/ggml-org/whisper.cpp/releases/latest/download/whisper-bin-x64.zip'
} else {
    $UrlWhisperBin = "https://github.com/ggml-org/whisper.cpp/releases/download/$VersionWhisper/whisper-bin-x64.zip"
}
$UrlWhisperModele = 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small-q5_1.bin'
$UrlKokoroModele  = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx'
$UrlKokoroVoix    = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin'
$UrlVosk          = 'https://alphacephei.com/vosk/models/vosk-model-small-fr-0.22.zip'
# Miroir rapide de Vosk (projet Rhasspy, sur Hugging Face) : le serveur officiel est très lent (~0,4 Mo/s mesuré le 30/12/2026,
# contre ~28 Mo/s pour le miroir). C'est le même fichier à l'octet près : son empreinte SHA-256 est vérifiée pour les deux sources.
$UrlVoskMiroir    = 'https://huggingface.co/rhasspy/vosk-models/resolve/main/fr/vosk-model-small-fr-0.22.zip'
$Sha256Vosk       = 'cabf6180e177eb9b3a9a9d43a437bd5e549f3a7d09525e5d69a3fed787be12ad'
$UrlSilero        = 'https://github.com/snakers4/silero-vad/raw/v6.2.3/src/silero_vad/data/silero_vad.onnx'

# --- Dossiers ----------------------------------------------------------------------------------
$App    = $PSScriptRoot
$Racine = Split-Path -Parent $App
$Temp   = Join-Path $env:LOCALAPPDATA 'Temp\athena-installation'     # pas TEMP : chemin abrégé (NOM~1) si le nom de session a un accent

$Dossiers = @{
    whisper    = Join-Path $Racine 'whisper'
    whisperCpu = Join-Path $Racine 'whisper-cpu'
    kokoro     = Join-Path $Racine 'kokoro'
    vosk       = Join-Path $Racine 'vosk'
    silero     = Join-Path $Racine 'silero'
}
$Venv = Join-Path $Racine 'venv'

$Erreurs = New-Object System.Collections.Generic.List[string]

# --- Outils ------------------------------------------------------------------------------------
function Write-Etape([string]$Texte) {
    Write-Host ''
    Write-Host "==> $Texte" -ForegroundColor Cyan
    if ($PourExe) { Write-Host "@@ETAPE|$Texte" }
}
function Write-Ok([string]$Texte)    { Write-Host "    [OK] $Texte" -ForegroundColor Green }
function Write-Passe([string]$Texte) { Write-Host "    [--] $Texte (déjà présent)" -ForegroundColor DarkGray }
function Write-Info([string]$Texte)  { Write-Host "    $Texte" }
function Write-Echec([string]$Texte) {
    Write-Host "    [ERREUR] $Texte" -ForegroundColor Red
    if ($PourExe) { Write-Host "@@ERREUR|$Texte" }
    $script:Erreurs.Add($Texte)
}

# Pour l'installateur .exe : la liste des éléments (« @@LIGNE|id|nom », annoncée avant le début) et l'état de chacun
# (« @@ITEM|id|état|texte » : attente, cours, ok, passe, erreur, saute). Les téléchargements de l'élément en cours
# donnent « @@PCT|id|pourcent|ko reçus|ko en tout ». En mode console (Installer.bat) : rien.
$script:ElementEnCours = ''
function Add-Element([string]$Id, [string]$Nom) { if ($PourExe) { Write-Host "@@LIGNE|$Id|$Nom" } }
function Set-Element([string]$Id, [string]$Etat, [string]$Texte = '') {
    $script:ElementEnCours = if ($Etat -eq 'cours') { $Id } else { '' }
    if ($PourExe) { Write-Host "@@ITEM|$Id|$Etat|$Texte" }
}
function Write-Pourcent([int]$Pct, [double]$Recus, [double]$Total) {
    Write-Host "@@PCT|$($script:ElementEnCours)|$Pct|$([long][math]::Floor($Recus / 1KB))|$([long][math]::Floor($Total / 1KB))"
}

function Test-Present([string]$Chemin) {
    if ($Forcer) { return $false }
    if (Test-Path $Chemin -PathType Container) { return $true }
    return (Test-Path $Chemin -PathType Leaf) -and ((Get-Item $Chemin).Length -gt 0)
}

# Télécharge dans un fichier .part puis le renomme : un téléchargement interrompu ne laisse jamais un fichier incomplet.
# Message d'une erreur, sans l'enveloppe de PowerShell (« Exception lors de l'appel de « GetResponse »… ») : la cause seule.
function Get-MessageErreur($Erreur) {
    $E = $Erreur.Exception
    while ($E.InnerException) { $E = $E.InnerException }
    $M = "$($E.Message)".Trim()
    if ($M -match '«\s*(.+?)\s*»\s*$') { $M = $Matches[1] }
    return $M
}

function Get-Fichier([string]$Url, [string]$Destination) {
    $Partiel = "$Destination.part"
    if (Test-Path $Partiel) { Remove-Item $Partiel -Force }
    Write-Info "Téléchargement de $(Split-Path -Leaf $Destination)…"

    $Curl = Get-Command curl.exe -ErrorAction SilentlyContinue   # livré avec Windows 10 (1803+) et 11 : rapide, avec progression
    if ($PourExe) {
        # Installateur .exe : téléchargement suivi (pourcentage), 3 essais.
        for ($Essai = 1; ; $Essai++) {
            try { Get-FichierSuivi $Url $Partiel (Split-Path -Leaf $Destination); break }
            catch {
                if (Test-Path $Partiel) { Remove-Item $Partiel -Force }
                if ($Essai -ge 3) { throw }
                Write-Info "Nouvel essai ($(Get-MessageErreur $_))…"
                Start-Sleep -Seconds 2
            }
        }
    } elseif ($Curl) {
        & $Curl.Source -L --fail --retry 3 --retry-delay 2 --progress-bar -o $Partiel $Url
        if ($LASTEXITCODE -ne 0) {
            if (Test-Path $Partiel) { Remove-Item $Partiel -Force }
            throw "échec du téléchargement (curl, code $LASTEXITCODE) : $Url"
        }
    } else {
        Invoke-WebRequest -Uri $Url -OutFile $Partiel -UseBasicParsing
    }
    Move-Item -Path $Partiel -Destination $Destination -Force
}

# Pour l'installateur .exe : télécharge en écrivant « @@PCT|… » à chaque pour cent gagné (l'installateur en fait une barre).
function Get-FichierSuivi([string]$Url, [string]$Partiel, [string]$Nom) {
    $Req = [Net.HttpWebRequest]::Create($Url)
    $Req.UserAgent = 'Athena-installateur'
    $Req.Timeout = 30000
    $Req.ReadWriteTimeout = 120000
    $Rep = $Req.GetResponse()
    try {
        $Total = $Rep.ContentLength
        $Entree = $Rep.GetResponseStream()
        $Sortie = [IO.File]::Create($Partiel)
        try {
            $Tampon = New-Object byte[] 262144
            $Lu = [long]0
            $Dernier = -1
            while (($N = $Entree.Read($Tampon, 0, $Tampon.Length)) -gt 0) {
                $Sortie.Write($Tampon, 0, $N)
                $Lu += $N
                if ($Total -gt 0) {
                    $Pct = [int][math]::Floor($Lu * 100 / $Total)
                    if ($Pct -ne $Dernier) { $Dernier = $Pct; Write-Pourcent $Pct $Lu $Total }
                }
            }
        } finally { $Sortie.Close(); $Entree.Close() }
        if ($Total -gt 0 -and $Lu -ne $Total) { throw "téléchargement incomplet ($Lu sur $Total octets)" }
    } finally { $Rep.Close() }
}

# Pour l'installateur .exe : « ollama pull » par l'API du serveur, pour suivre la progression (le programme ollama l'écrit en couleurs sur une seule ligne).
function Get-ModeleSuivi([string]$Adresse, [string]$Nom) {
    $Req = [Net.HttpWebRequest]::Create("$Adresse/api/pull")
    $Req.Method = 'POST'
    $Req.ContentType = 'application/json'
    $Req.Timeout = 30000
    $Req.ReadWriteTimeout = 600000
    $Corps = [Text.Encoding]::UTF8.GetBytes((@{ model = $Nom; stream = $true } | ConvertTo-Json -Compress))
    $Flux = $Req.GetRequestStream(); $Flux.Write($Corps, 0, $Corps.Length); $Flux.Close()
    $Rep = $Req.GetResponse()
    try {
        $Lecteur = New-Object IO.StreamReader($Rep.GetResponseStream(), [Text.Encoding]::UTF8)
        $Totaux = @{}; $Faits = @{}; $Dernier = -1; $Fini = $false
        while ($null -ne ($Ligne = $Lecteur.ReadLine())) {
            if (-not $Ligne.Trim()) { continue }
            $J = $Ligne | ConvertFrom-Json
            if ($J.PSObject.Properties['error'] -and $J.error) { throw "Ollama : $($J.error)" }
            if ($J.PSObject.Properties['digest'] -and $J.PSObject.Properties['total'] -and $J.total) {
                $Totaux[$J.digest] = [double]$J.total
                $Faits[$J.digest]  = if ($J.PSObject.Properties['completed']) { [double]$J.completed } else { 0.0 }
                $T = ($Totaux.Values | Measure-Object -Sum).Sum
                $F = ($Faits.Values | Measure-Object -Sum).Sum
                $Pct = [int][math]::Floor($F * 100 / $T)
                if ($Pct -gt $Dernier) { $Dernier = $Pct; Write-Pourcent $Pct $F $T }      # jamais en arrière quand une couche s'ajoute
            }
            if ($J.PSObject.Properties['status'] -and $J.status -eq 'success') { $Fini = $true }
        }
        if (-not $Fini) { throw "téléchargement de $Nom interrompu" }
    } finally { $Rep.Close() }
}

function Get-Archive([string]$Url, [string]$Nom) {
    New-Item -ItemType Directory -Force -Path $Temp | Out-Null
    $Zip = Join-Path $Temp $Nom
    Get-Fichier $Url $Zip
    $Extrait = Join-Path $Temp ([IO.Path]::GetFileNameWithoutExtension($Nom))
    if (Test-Path $Extrait) { Remove-Item $Extrait -Recurse -Force }
    Expand-Archive -Path $Zip -DestinationPath $Extrait -Force
    return $Extrait
}

# Comme Get-Archive, mais essaie plusieurs sources dans l'ordre et refuse un fichier dont l'empreinte SHA-256 n'est pas
# celle attendue (miroir modifié ou téléchargement abîmé) : le fichier est effacé et la source suivante est essayée.
function Get-ArchiveVerifiee([object[]]$Sources, [string]$Nom, [string]$Sha256) {
    New-Item -ItemType Directory -Force -Path $Temp | Out-Null
    $Zip = Join-Path $Temp $Nom
    $Raisons = @()
    foreach ($S in $Sources) {
        Write-Info "Source : $($S.Nom)"
        try {
            Get-Fichier $S.Url $Zip
            $Empreinte = (Get-FileHash -Algorithm SHA256 -LiteralPath $Zip).Hash.ToLowerInvariant()
            if ($Empreinte -ne $Sha256.ToLowerInvariant()) { throw 'fichier différent de celui attendu (empreinte SHA-256 incorrecte), refusé' }
            $Extrait = Join-Path $Temp ([IO.Path]::GetFileNameWithoutExtension($Nom))
            if (Test-Path $Extrait) { Remove-Item $Extrait -Recurse -Force }
            Expand-Archive -Path $Zip -DestinationPath $Extrait -Force
            return $Extrait
        } catch {
            if (Test-Path $Zip) { Remove-Item $Zip -Force }
            $Raisons += "$($S.Nom) : $(Get-MessageErreur $_)"
            Write-Info "$($S.Nom) indisponible : $(Get-MessageErreur $_)"
        }
    }
    throw ('aucune source n''a fonctionné (' + ($Raisons -join ' ; ') + ')')
}

# Mémoire de la plus grosse carte graphique présente, en Go (0 = inconnue). Lue dans le registre : Win32_VideoController plafonne à 4 Go.
function Get-MemoireGraphique {
    $Max = 0.0
    $Presentes = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
    foreach ($C in Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}' -ErrorAction SilentlyContinue) {
        $V = Get-ItemProperty -LiteralPath $C.PSPath -ErrorAction SilentlyContinue
        if (-not $V -or $Presentes -notcontains $V.DriverDesc) { continue }      # trace d'une ancienne carte retirée du PC
        $O = $V.'HardwareInformation.qwMemorySize'
        if ($O -and ($O / 1GB) -gt $Max) { $Max = $O / 1GB }
    }
    return [math]::Round($Max, 1)
}

# Modèle indiqué dans un config.toml, section [llm] ('' si absent).
function Get-ModeleConfig([string]$Fichier) {
    $Section = ''
    foreach ($L in [IO.File]::ReadAllLines($Fichier)) {
        if ($L -match '^\s*\[([^\]]+)\]') { $Section = $Matches[1] }
        elseif ($Section -eq 'llm' -and $L -match '^\s*modele\s*=\s*["'']([^"'']+)["'']') { return $Matches[1] }
    }
    return ''
}

# Change seulement la ligne « modele = ... » de la section [llm] (commentaires et fins de ligne gardés, UTF-8 sans BOM : Athena l'exige).
function Set-ModeleConfig([string]$Fichier, [string]$Nom) {
    $Texte = [IO.File]::ReadAllText($Fichier)
    $Neuf  = ([regex]'(?ms)(^\[llm\].*?^modele\s*=\s*)"[^"\r\n]*"').Replace($Texte, ('${1}"' + $Nom + '"'), 1)
    [IO.File]::WriteAllText($Fichier, $Neuf, (New-Object Text.UTF8Encoding($false)))
    if ((Get-ModeleConfig $Fichier) -ne $Nom) { throw "le modèle n'a pas pu être écrit dans config.toml" }
}

# Choix du modèle : la question est toujours posée, la carte graphique décide seulement du modèle conseillé (Entrée = conseillé).
function Select-Modele([double]$Go, [bool]$Clavier) {
    $Defaut = '1'
    if ($Go -ge 7.5) { $Defaut = '2'; Write-Info "Ta carte graphique a $Go Go de mémoire : assez pour le modèle complet." }
    elseif ($Go -ge 1) { Write-Info "Ta carte graphique a $Go Go de mémoire : c'est peu pour le modèle complet, qui en demande 8." }
    else { Write-Info 'Je n''ai pas trouvé de carte graphique avec sa propre mémoire : les réponses seront lentes.' }
    $C1 = if ($Defaut -eq '1') { ' (conseillé)' } else { '' }
    $C2 = if ($Defaut -eq '2') { ' (conseillé)' } else { '' }
    Write-Info "  1. qwen3.5:4b$C1 : ~3,3 Go à télécharger, plus rapide, mais se trompe plus souvent, surtout en résumant les mails"
    Write-Info "  2. qwen3.5:9b$C2 : ~6,6 Go à télécharger, plus fiable, mais lent avec moins de 8 Go de mémoire graphique"
    Write-Info "  3. les deux : ~9,9 Go à télécharger ; tu passes de l'un à l'autre dans Athena (Réglages > Changer de modèle)"
    $Rep = ''
    if ($Clavier) { do { $Rep = "$(Read-Host "    Ton choix : 1, 2 ou 3 (Entrée = $Defaut)")".Trim() } while ($Rep -notin '', '1', '2', '3') }
    if (-not $Rep) { $Rep = $Defaut }
    $Conseille = if ($Defaut -eq '2') { 'qwen3.5:9b' } else { 'qwen3.5:4b' }
    if ($Rep -eq '3') {
        $Choix = $Conseille
        $Script:ModeleEnPlus = if ($Conseille -eq 'qwen3.5:9b') { 'qwen3.5:4b' } else { 'qwen3.5:9b' }
        Write-Ok "Les deux modèles seront téléchargés ; Athena démarrera avec $Choix (conseillé pour ta carte)"
    } else {
        $Choix = if ($Rep -eq '2') { 'qwen3.5:9b' } else { 'qwen3.5:4b' }
        Write-Ok "Modèle retenu : $Choix (pour changer ou en télécharger un autre plus tard : Réglages > Changer de modèle, dans Athena)"
    }
    return $Choix
}

# Lance une commande sans montrer ses messages d'erreur. Avec 'Stop', PowerShell 5.1 ARRÊTERAIT le script au moindre texte
# écrit par un programme sur sa sortie d'erreur redirigée, même un simple avertissement.
function Invoke-Discret([scriptblock]$Bloc) {
    $ErrorActionPreference = 'Continue'
    try { & $Bloc 2>$null } catch { }
}

# Python 3.12 (64 bits) : là où son installateur s'est enregistré, puis les dossiers habituels, puis le lanceur « py ».
# La commande « python » seule n'est pas utilisée : sous Windows, elle ouvre souvent le Microsoft Store.
function Find-Python {
    $Pistes = @()
    foreach ($R in 'HKCU:\Software\Python\PythonCore\3.12\InstallPath', 'HKLM:\Software\Python\PythonCore\3.12\InstallPath') {
        $Cle = Get-ItemProperty $R -ErrorAction SilentlyContinue
        if ($Cle) {
            $Pistes += $Cle.ExecutablePath
            if ($Cle.'(default)') { $Pistes += Join-Path $Cle.'(default)' 'python.exe' }
        }
    }
    $Pistes += Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
    $Pistes += Join-Path $env:ProgramFiles 'Python312\python.exe'
    $Py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($Py) { $Pistes += Invoke-Discret { & $Py.Source -3.12 -c 'import sys;print(sys.executable)' } }
    foreach ($P in $Pistes) {
        if (-not $P -or -not (Test-Path -LiteralPath $P -PathType Leaf)) { continue }
        if ("$(Invoke-Discret { & $P -c 'import sys;print(sys.version_info[:2]==(3,12) and sys.maxsize>2**32)' })".Trim() -eq 'True') { return $P }
    }
}

# Ollama : PATH de cette fenêtre, PATH enregistré dans Windows (une fenêtre ouverte avant l'installation ne le voit pas),
# dossier habituel, liste des programmes installés, puis Ollama déjà lancé.
function Find-Ollama {
    $Pistes = @()
    $Cmd = Get-Command ollama.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Cmd) { $Pistes += $Cmd.Source }
    $Pistes += Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
    $Pistes += Join-Path $env:ProgramFiles 'Ollama\ollama.exe'
    foreach ($Portee in 'User', 'Machine') {
        foreach ($D in ([string][Environment]::GetEnvironmentVariable('Path', $Portee)) -split ';') {
            if ($D.Trim(' "')) { $Pistes += $D.Trim(' "').TrimEnd('\') + '\ollama.exe' }
        }
    }
    foreach ($R in 'HKCU:', 'HKLM:') {
        Get-ItemProperty "$R\Software\Microsoft\Windows\CurrentVersion\Uninstall\*" -ErrorAction SilentlyContinue |
            Where-Object { $_.PSObject.Properties['DisplayName'] -and $_.DisplayName -like 'Ollama*' -and $_.PSObject.Properties['InstallLocation'] -and $_.InstallLocation } |
            ForEach-Object { $Pistes += $_.InstallLocation.Trim('"').TrimEnd('\') + '\ollama.exe' }
    }
    Get-Process ollama -ErrorAction SilentlyContinue | ForEach-Object { $Pistes += $_.Path }
    foreach ($P in $Pistes) { if ($P -and (Test-Path -LiteralPath $P -PathType Leaf)) { return $P } }
}

# Démarrage d'Ollama avec Windows. Son application (fenêtre + icône près de l'horloge) s'y inscrit toute seule, mais Athena n'en a pas besoin :
# elle lance elle-même le serveur, sans fenêtre. On utilise l'interrupteur de Windows (Gestionnaire des tâches > Applications de démarrage) :
# il tient même si Ollama recrée son raccourci, et l'utilisateur peut le réactiver là. Le premier octet est impair = désactivé.
$CleDemarrage = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder'
function Test-OllamaAuDemarrage {
    if (-not (Test-Path (Join-Path ([Environment]::GetFolderPath('Startup')) 'Ollama.lnk'))) { return $false }
    $V = (Get-ItemProperty $CleDemarrage -ErrorAction SilentlyContinue).'Ollama.lnk'
    return -not ($V -and ($V[0] -band 1))
}
function Disable-ApplicationOllama([int]$Attente) {
    try {
        if (-not (Test-Path $CleDemarrage)) { New-Item $CleDemarrage -Force | Out-Null }
        New-ItemProperty $CleDemarrage -Name 'Ollama.lnk' -PropertyType Binary -Value ([byte[]](3,0,0,0,0,0,0,0,0,0,0,0)) -Force | Out-Null
        # Juste après son installation, l'application met quelques secondes à s'ouvrir.
        for ($i = 0; $i -lt $Attente -and -not (Get-Process 'ollama app' -ErrorAction SilentlyContinue); $i++) { Start-Sleep 1 }
        if (Get-Process 'ollama app' -ErrorAction SilentlyContinue) {
            Start-Sleep 2
            Get-Process 'ollama app', 'ollama' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        }
        Write-Ok 'Ollama ne s''ouvrira plus tout seul : Athena le lance en arrière-plan quand elle en a besoin'
    } catch { Write-Info "Ollama s'ouvrira avec Windows ($($_.Exception.Message)). Tu peux le désactiver dans le Gestionnaire des tâches > Applications de démarrage." }
}

# Whisper et la détection de parole ont besoin de ces bibliothèques, absentes d'un Windows neuf.
function Test-VisualC {
    foreach ($D in 'msvcp140.dll', 'msvcp140_1.dll', 'vcruntime140.dll', 'vcruntime140_1.dll', 'vcomp140.dll') {
        if (-not (Test-Path (Join-Path $env:SystemRoot "System32\$D"))) { return $false }
    }
    return $true
}

# Installe un programme avec winget. Ne retourne rien : c'est à l'appelant de vérifier que le programme est bien là.
function Install-Programme([string]$Id, [string]$Nom) {
    $Winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    $Exe = if ($Winget) { $Winget.Source } else { Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\winget.exe' }
    if (-not (Test-Path $Exe)) {
        Write-Info 'winget est introuvable : installe « Programme d''installation d''application » depuis le Microsoft Store.'
        return
    }
    Write-Info "Installation de $Nom avec winget (accepte si Windows demande une autorisation)…"
    & $Exe install --id $Id -e --source winget --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { Write-Info ("winget a répondu par le code 0x{0:X8}." -f $LASTEXITCODE) }
}

# Crée « Athena.lnk » dans $Dossier. Un raccourci du même nom qui mène à une AUTRE installation encore présente n'est pas touché.
function New-Raccourci([string]$Dossier, [string]$Endroit) {
    try {
        if (-not $Dossier -or -not (Test-Path -LiteralPath $Dossier)) { throw 'dossier introuvable' }
        $Lanceur = Join-Path $Venv 'Scripts\pythonw.exe'
        $Lien = Join-Path $Dossier 'Athena.lnk'
        $R = (New-Object -ComObject WScript.Shell).CreateShortcut($Lien)      # ouvre aussi un raccourci existant
        if ($R.TargetPath -and $R.TargetPath -ne $Lanceur -and (Test-Path -LiteralPath $R.TargetPath)) {
            Write-Info "Raccourci $Endroit gardé : il mène déjà à $($R.TargetPath)"
            return
        }
        $R.TargetPath       = $Lanceur                                        # sans console
        $R.Arguments        = '"' + (Join-Path $App 'Athena.pyw') + '"'
        $R.WorkingDirectory = $App
        $R.IconLocation     = (Join-Path $App 'assets\athena-qt.ico') + ',0'
        $R.Description      = 'Athena, assistant vocal local'
        $R.Save()
        Write-Ok "Raccourci $Endroit"
    } catch { Write-Info "Raccourci $Endroit non créé ($($_.Exception.Message)). Athena.bat marche quand même." }     # confort : pas une erreur d'installation
}

# --- Installateur .exe : il demande seulement la mémoire graphique (pour conseiller un modèle) ------------------
if ($MemoireGraphique) {
    Write-Host "@@VRAM|$((Get-MemoireGraphique).ToString([Globalization.CultureInfo]::InvariantCulture))"
    exit 0
}

# --- Vérifications de départ -------------------------------------------------------------------
Write-Host ''
Write-Host 'Installation d''Athena' -ForegroundColor White
Write-Host "Code    : $App"
Write-Host "Modèles : $Racine"

if (-not (Test-Path (Join-Path $App 'engine.py'))) {
    Write-Host ''
    Write-Host 'Ce script doit être lancé depuis le dossier du code d''Athena (celui qui contient engine.py).' -ForegroundColor Red
    exit 1
}
if ([Environment]::OSVersion.Platform -ne 'Win32NT') {
    Write-Host 'Athena ne fonctionne que sous Windows.' -ForegroundColor Red
    exit 1
}

# --- 1. Arborescence ---------------------------------------------------------------------------
Write-Etape 'Création des dossiers'
foreach ($D in $Dossiers.Values) { New-Item -ItemType Directory -Force -Path $D | Out-Null }
Write-Ok "Dossiers prêts dans $Racine"

# --- Modèle de langage : choisi avant les longs téléchargements ------------------------------------
$Config = Join-Path $App 'config.toml'
$ConfigExistante = Test-Path $Config
# $ModeleEnPlus : 2e modèle à télécharger (-ModeleEnPlus, ou choix « les deux » de Select-Modele)
foreach ($M in $ModeleOllama, $ModeleEnPlus) {
    if ($M -and $M -notmatch '^[\w./:-]+$') {
        Write-Host "Nom de modèle invalide : $M" -ForegroundColor Red
        exit 1
    }
}
if (-not $SansOllama) { Write-Etape 'Modèle de langage' }
if ($ModeleOllama) {
    if (-not $SansOllama) { Write-Ok "$ModeleOllama (demandé avec -ModeleOllama)" }
    if ($ConfigExistante -and (Get-ModeleConfig $Config) -ne $ModeleOllama) { Write-Info 'Ton config.toml n''est pas modifié : pour utiliser ce modèle, change « modele » dans la section [llm].' }
} elseif ($ConfigExistante) {
    $ModeleOllama = Get-ModeleConfig $Config
    if (-not $ModeleOllama) { $ModeleOllama = 'qwen3.5:9b' }                # ligne retirée : valeur par défaut d'Athena
    if (-not $SansOllama) { Write-Ok "$ModeleOllama (choisi dans config.toml)" }
} elseif ($SansOllama) { $ModeleOllama = 'qwen3.5:9b' }
else { $ModeleOllama = Select-Modele (Get-MemoireGraphique) (-not $SansQuestions -and -not [Console]::IsInputRedirected) }
$ATelecharger = @($ModeleOllama, $ModeleEnPlus | Where-Object { $_ })

# Liste affichée par l'installateur .exe, dans l'ordre de l'installation
if (-not $SansPython) { Add-Element 'python' 'Python 3.12' }
if (-not $SansOllama) { Add-Element 'ollama' 'Ollama' }
Add-Element 'vcredist'   'Composants Visual C++'
Add-Element 'whisperbin' 'Whisper : programme'
Add-Element 'whispermod' 'Whisper : modèle'
Add-Element 'kokoro1'    'Kokoro : modèle de voix'
Add-Element 'kokoro2'    'Kokoro : voix'
Add-Element 'vosk'       'Vosk : mot de réveil'
Add-Element 'silero'     'Silero : fin de phrase'
if (-not $SansPython) { Add-Element 'venv' 'Bibliothèques Python' }
if (-not $SansOllama) { for ($i = 0; $i -lt $ATelecharger.Count; $i++) { Add-Element "modele$($i + 1)" "Modèle $($ATelecharger[$i])" } }

# --- Programmes nécessaires : Python, Ollama, Visual C++ ------------------------------------------
Write-Etape 'Programmes nécessaires'
$PythonExe = $null
$OllamaExe = $null
if (-not $SansPython) {
    $PythonExe = Find-Python
    if ($PythonExe) { Write-Passe 'Python 3.12'; Set-Element 'python' 'passe' }
    else {
        Set-Element 'python' 'cours' 'Installation…'
        Install-Programme 'Python.Python.3.12' 'Python 3.12'
        $PythonExe = Find-Python
        if ($PythonExe) { Write-Ok 'Python 3.12 installé'; Set-Element 'python' 'ok' }
        else { Set-Element 'python' 'erreur'; Write-Echec 'Python 3.12 n''a pas pu être installé : installe-le depuis https://www.python.org/downloads/release/python-31210/, puis relance ce script.' }
    }
}
if (-not $SansOllama) {
    $OllamaExe = Find-Ollama
    if ($OllamaExe) {
        Write-Passe 'Ollama'
        Set-Element 'ollama' 'passe'
        # Ollama était là avant Athena : il sert peut-être à autre chose, on demande.
        if ((Test-OllamaAuDemarrage) -and -not $SansQuestions -and -not [Console]::IsInputRedirected) {
            Write-Info 'Ollama s''ouvre avec Windows. Athena n''en a pas besoin : elle le lance elle-même, sans fenêtre.'
            if ("$(Read-Host '    Ne plus l''ouvrir avec Windows ? Réponds non si un autre programme s''en sert (o/N)')" -match '^\s*(o|oui|y|yes)\s*$') { Disable-ApplicationOllama 0 }
        }
    }
    else {
        Set-Element 'ollama' 'cours' 'Installation (plus de 1 Go)…'
        Install-Programme 'Ollama.Ollama' 'Ollama (plus de 1 Go, patiente)'
        $OllamaExe = Find-Ollama
        if ($OllamaExe) { Write-Ok 'Ollama installé'; Disable-ApplicationOllama 15; Set-Element 'ollama' 'ok' }
        else { Set-Element 'ollama' 'erreur'; Write-Echec 'Ollama est introuvable après son installation : installe-le depuis https://ollama.com avec ton compte Windows habituel (pas un autre compte administrateur), puis relance ce script.' }
    }
    if ($OllamaExe) { Write-Info "Emplacement : $OllamaExe" }
}
if (Test-VisualC) { Write-Passe 'Composants Visual C++'; Set-Element 'vcredist' 'passe' }
else {
    Set-Element 'vcredist' 'cours' 'Installation…'
    Install-Programme 'Microsoft.VCRedist.2015+.x64' 'Visual C++ (composants de Microsoft)'
    if (Test-VisualC) { Write-Ok 'Composants Visual C++ installés'; Set-Element 'vcredist' 'ok' }
    else { Set-Element 'vcredist' 'erreur'; Write-Echec 'Les composants Visual C++ manquent (la voix ne marchera pas) : installe https://aka.ms/vs/17/release/vc_redist.x64.exe, puis relance ce script.' }
}

# --- 2. Whisper (programmes) -------------------------------------------------------------------
Write-Etape 'Whisper : programmes (whisper.cpp, version processeur)'
$WhisperServer = Join-Path $Dossiers.whisperCpu 'whisper-server.exe'
if (Test-Present $WhisperServer) {
    Write-Passe 'whisper-server.exe'
    Set-Element 'whisperbin' 'passe'
} else {
    Set-Element 'whisperbin' 'cours'
    try {
        $Extrait = Get-Archive $UrlWhisperBin 'whisper-bin-x64.zip'
        $Serveur = Get-ChildItem -Path $Extrait -Recurse -Filter 'whisper-server.exe' | Select-Object -First 1
        if (-not $Serveur) { throw 'whisper-server.exe introuvable dans l''archive de whisper.cpp' }
        $Source = $Serveur.DirectoryName   # en général un sous-dossier « Release »
        Copy-Item -Path (Join-Path $Source '*') -Destination $Dossiers.whisperCpu -Recurse -Force
        # Repli d'Athena si le serveur ne démarre pas : whisper-cli.exe et ses DLL dans whisper\
        Copy-Item -Path (Join-Path $Source 'whisper-cli.exe') -Destination $Dossiers.whisper -Force -ErrorAction SilentlyContinue
        Copy-Item -Path (Join-Path $Source '*.dll') -Destination $Dossiers.whisper -Force -ErrorAction SilentlyContinue
        Write-Ok 'whisper-server.exe installé dans whisper-cpu\'
        Set-Element 'whisperbin' 'ok'
    } catch {
        Set-Element 'whisperbin' 'erreur'
        Write-Echec "Whisper (programmes) : $($_.Exception.Message)"
        Write-Info 'Télécharge whisper-bin-x64.zip à la main : https://github.com/ggml-org/whisper.cpp/releases'
    }
}

# --- 3. Whisper (modèle) -----------------------------------------------------------------------
Write-Etape 'Whisper : modèle ggml-small-q5_1.bin (~190 Mo)'
$WhisperModele = Join-Path $Dossiers.whisper 'ggml-small-q5_1.bin'
if (Test-Present $WhisperModele) { Write-Passe 'ggml-small-q5_1.bin'; Set-Element 'whispermod' 'passe' }
else {
    Set-Element 'whispermod' 'cours'
    try   { Get-Fichier $UrlWhisperModele $WhisperModele; Write-Ok 'Modèle Whisper installé'; Set-Element 'whispermod' 'ok' }
    catch { Set-Element 'whispermod' 'erreur'; Write-Echec "Modèle Whisper : $($_.Exception.Message)" }
}

# --- 4. Kokoro ---------------------------------------------------------------------------------
Write-Etape 'Kokoro : synthèse vocale (~340 Mo)'
foreach ($Fichier in @(@{ Url = $UrlKokoroModele; Nom = 'kokoro-v1.0.onnx'; Id = 'kokoro1' },
                       @{ Url = $UrlKokoroVoix;   Nom = 'voices-v1.0.bin';  Id = 'kokoro2' })) {
    $Dest = Join-Path $Dossiers.kokoro $Fichier.Nom
    if (Test-Present $Dest) { Write-Passe $Fichier.Nom; Set-Element $Fichier.Id 'passe'; continue }
    Set-Element $Fichier.Id 'cours'
    try   { Get-Fichier $Fichier.Url $Dest; Write-Ok "$($Fichier.Nom) installé"; Set-Element $Fichier.Id 'ok' }
    catch { Set-Element $Fichier.Id 'erreur'; Write-Echec "Kokoro ($($Fichier.Nom)) : $($_.Exception.Message)" }
}

# --- 5. Vosk -----------------------------------------------------------------------------------
Write-Etape 'Vosk : mot de réveil « Athena » (~40 Mo)'
$VoskModele = Join-Path $Dossiers.vosk 'vosk-model-small-fr-0.22'
if (Test-Present $VoskModele) { Write-Passe 'vosk-model-small-fr-0.22'; Set-Element 'vosk' 'passe' }
else {
    Set-Element 'vosk' 'cours'
    try {
        $SourcesVosk = @(
            @{ Nom = 'miroir Hugging Face (Rhasspy)'; Url = $UrlVoskMiroir },
            @{ Nom = 'serveur officiel de Vosk';      Url = $UrlVosk }
        )
        $Extrait = Get-ArchiveVerifiee $SourcesVosk 'vosk-model-small-fr-0.22.zip' $Sha256Vosk
        $Interne = Get-ChildItem -Path $Extrait -Directory -Filter 'vosk-model-small-fr-0.22' -Recurse | Select-Object -First 1
        if (-not $Interne) { throw 'dossier vosk-model-small-fr-0.22 introuvable dans l''archive' }
        if (Test-Path $VoskModele) { Remove-Item $VoskModele -Recurse -Force }
        Move-Item -Path $Interne.FullName -Destination $VoskModele
        Write-Ok 'Modèle Vosk installé'
        Set-Element 'vosk' 'ok'
    } catch {
        Set-Element 'vosk' 'erreur'
        Write-Echec "Vosk : $($_.Exception.Message)"
    }
}

# --- 6. Silero ---------------------------------------------------------------------------------
Write-Etape 'Silero VAD : détection de fin de phrase (~2 Mo)'
$SileroModele = Join-Path $Dossiers.silero 'silero_vad.onnx'
if (Test-Present $SileroModele) { Write-Passe 'silero_vad.onnx'; Set-Element 'silero' 'passe' }
else {
    Set-Element 'silero' 'cours'
    try   { Get-Fichier $UrlSilero $SileroModele; Write-Ok 'Modèle Silero installé'; Set-Element 'silero' 'ok' }
    catch { Set-Element 'silero' 'erreur'; Write-Echec "Silero : $($_.Exception.Message)" }
}

# --- 7. Python ---------------------------------------------------------------------------------
# pip dans le venv. Juste après l'installation de Python, un antivirus peut bloquer un instant ses fichiers tout neufs
# (constaté le 24/12/2026 : échec sous l'installateur .exe, réussite à la main juste après) : 3 essais espacés.
# Le message de chaque essai va dans le journal (installation.log pour l'installateur .exe).
function Test-Pip([string]$Py) {
    $null = Invoke-Discret { & $Py -m pip --version }
    return ($LASTEXITCODE -eq 0)
}
function Install-Pip([string]$Py) {
    if (Test-Pip $Py) { return }
    for ($Essai = 1; $Essai -le 3; $Essai++) {
        if ($Essai -gt 1) {
            Write-Info "Nouvel essai dans $(5 * ($Essai - 1)) secondes…"
            Start-Sleep -Seconds (5 * ($Essai - 1))
        }
        Write-Info "Installation de pip (essai $Essai sur 3)…"
        & $Py -m ensurepip --upgrade --default-pip
        $Code = $LASTEXITCODE
        if ($Code -eq 0 -and (Test-Pip $Py)) { Write-Ok 'pip installé'; return }
        Write-Info "pip : échec (code $Code), voir le message juste au-dessus."
    }
    throw 'pip n''a pas pu être installé dans le venv (message complet dans le journal)'
}

if ($SansPython) {
    Write-Etape 'Python : sauté (-SansPython)'
} else {
    Write-Etape 'Python 3.12 : environnement et dépendances'
    $VenvPython = Join-Path $Venv 'Scripts\python.exe'
    $env:PYTHONIOENCODING = 'utf-8'              # messages de Python et de pip lisibles dans le journal (accents)
    $env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
    Set-Element 'venv' 'cours' 'Préparation…'
    try {
        if ((Test-Path $VenvPython) -and -not $Forcer) {
            Write-Passe 'venv'
        } else {
            if (-not $PythonExe) { throw 'venv impossible à créer sans Python 3.12' }
            Set-Element 'venv' 'cours' 'Création du venv…'
            Write-Info 'Création du venv…'
            # Sans pip : en cas d'échec, « python -m venv » cache le vrai message d'ensurepip. pip est installé juste après.
            & $PythonExe -m venv --without-pip $Venv
            if ($LASTEXITCODE -ne 0) { throw 'la création du venv a échoué' }
            Write-Ok 'venv créé'
        }
        Install-Pip $VenvPython      # aussi pour un venv déjà là mais sans pip (installation précédente interrompue)
        Set-Element 'venv' 'cours' 'Installation…'
        Write-Info 'Installation des dépendances (requirements.txt)…'
        & $VenvPython -m pip install --upgrade pip --quiet --disable-pip-version-check
        & $VenvPython -m pip install -r (Join-Path $App 'requirements.txt') --disable-pip-version-check
        if ($LASTEXITCODE -ne 0) { throw 'pip install a échoué (voir les messages ci-dessus)' }
        Write-Ok 'Dépendances Python installées'
        Set-Element 'venv' 'ok'
    } catch {
        Set-Element 'venv' 'erreur'
        Write-Echec "Python : $($_.Exception.Message)"
    }
}

# --- 8. Configuration --------------------------------------------------------------------------
Write-Etape 'Configuration'
if ($ConfigExistante) {
    Write-Passe 'config.toml'   # jamais écrasé, même avec -Forcer : il contient tes réglages
} else {
    Copy-Item (Join-Path $App 'config.exemple.toml') $Config
    try { Set-ModeleConfig $Config $ModeleOllama } catch { Write-Echec "Configuration : $($_.Exception.Message). Écris modele = ""$ModeleOllama"" dans la section [llm]." }
    Write-Ok "config.toml créé à partir de config.exemple.toml (modèle : $ModeleOllama)"
}

# --- 9. Ollama ---------------------------------------------------------------------------------
if ($SansOllama) {
    Write-Etape 'Ollama : sauté (-SansOllama)'
} else {
    Write-Etape "Ollama : téléchargement $(if ($ATelecharger.Count -gt 1) { 'des modèles' } else { 'du modèle' }) $($ATelecharger -join ' et ')"
    if (-not $OllamaExe) {
        for ($i = 1; $i -le $ATelecharger.Count; $i++) { Set-Element "modele$i" 'erreur' }
        Write-Echec "Modèle $($ATelecharger -join ' et ') non téléchargé : Ollama manque."
    } else {
        $Rang = 0
        try {
            # Le serveur doit tourner. 127.0.0.1 et pas « localhost » : Windows essaie d'abord IPv6, ce qui peut dépasser le délai.
            $Adresse = 'http://127.0.0.1:11434'
            $EnMarche = $false
            for ($i = 0; $i -lt 60 -and -not $EnMarche; $i++) {
                try { Invoke-WebRequest -Uri $Adresse -UseBasicParsing -TimeoutSec 3 | Out-Null; $EnMarche = $true } catch {}
                if ($EnMarche) { break }
                if ($i -eq 5) {     # quelques secondes de patience : juste après son installation, Ollama se lance tout seul
                    Write-Info 'Démarrage du serveur Ollama…'
                    $env:VK_LOADER_LAYERS_DISABLE = '~implicit~'     # sans les modules de capture vidéo, qui peuvent faire planter Ollama (voir engine.py)
                    Start-Process -FilePath $OllamaExe -ArgumentList 'serve' -WindowStyle Hidden
                }
                Start-Sleep -Milliseconds 700
            }
            if (-not $EnMarche) { throw "le serveur Ollama ne répond pas sur $Adresse : lance Ollama depuis le menu Démarrer, puis relance ce script" }
            $Noms = @((Invoke-RestMethod -Uri "$Adresse/api/tags" -TimeoutSec 15).models | ForEach-Object { $_.name })
            foreach ($M in $ATelecharger) {
                $Rang++
                if (($Noms -contains $M -or $Noms -contains "${M}:latest") -and -not $Forcer) {
                    Write-Passe $M
                    Set-Element "modele$Rang" 'passe'
                } else {
                    Set-Element "modele$Rang" 'cours'
                    if ($PourExe) { Get-ModeleSuivi $Adresse $M }
                    else {
                        & $OllamaExe pull $M
                        if ($LASTEXITCODE -ne 0) { throw "« ollama pull $M » a échoué" }
                    }
                    Write-Ok "$M installé"
                    Set-Element "modele$Rang" 'ok'
                }
            }
        } catch {
            for ($i = [math]::Max($Rang, 1); $i -le $ATelecharger.Count; $i++) { Set-Element "modele$i" 'erreur' }
            Write-Echec "Ollama : $($_.Exception.Message)"
        }
    }
}

# --- 10. Raccourcis ------------------------------------------------------------------------------
if ($SansRaccourcis) {
    Write-Etape 'Raccourcis : sauté (-SansRaccourcis)'
} elseif (-not (Test-Path (Join-Path $Venv 'Scripts\pythonw.exe'))) {
    Write-Etape 'Raccourcis : sauté (Python n''est pas installé)'
} else {
    Write-Etape 'Raccourcis « Athena »'
    New-Raccourci ([Environment]::GetFolderPath('Desktop'))  'sur le Bureau'
    New-Raccourci ([Environment]::GetFolderPath('Programs')) 'dans le menu Démarrer'
}

# --- Nettoyage et bilan ------------------------------------------------------------------------
if (Test-Path $Temp) { Remove-Item $Temp -Recurse -Force -ErrorAction SilentlyContinue }

Write-Etape 'Bilan'
$Attendus = [ordered]@{
    'whisper-cpu\whisper-server.exe'       = $WhisperServer
    'whisper\ggml-small-q5_1.bin'          = $WhisperModele
    'kokoro\kokoro-v1.0.onnx'              = Join-Path $Dossiers.kokoro 'kokoro-v1.0.onnx'
    'kokoro\voices-v1.0.bin'               = Join-Path $Dossiers.kokoro 'voices-v1.0.bin'
    'vosk\vosk-model-small-fr-0.22'        = $VoskModele
    'silero\silero_vad.onnx'               = $SileroModele
}
if (-not $SansPython) {
    $Attendus['venv\Scripts\python.exe'] = Join-Path $Venv 'Scripts\python.exe'
    $Attendus['venv : pip']               = Join-Path $Venv 'Lib\site-packages\pip'
    $Attendus['venv : PySide6 (fenêtre)']  = Join-Path $Venv 'Lib\site-packages\PySide6'
}

$Manquants = 0
foreach ($Nom in $Attendus.Keys) {
    if (Test-Path $Attendus[$Nom]) { Write-Host "    [OK]       $Nom" -ForegroundColor Green }
    else { Write-Host "    [MANQUANT] $Nom" -ForegroundColor Red; $Manquants++ }
}

# --- Pour finir : Configurer.bat (recherche web et audio) ------------------------------------------------------
$ConfigPython = Join-Path $Venv 'Scripts\python.exe'
$ConfigFaite  = $false
if ($SansQuestions) {
    Write-Etape 'Configuration (recherche web, audio, messagerie) : sauté (-SansQuestions)'
} elseif (-not (Test-Path $ConfigPython)) {
    Write-Etape 'Configuration (recherche web, audio, messagerie) : sauté (Python n''est pas installé)'
} elseif ([Console]::IsInputRedirected) {
    Write-Etape 'Configuration (recherche web, audio, messagerie) : sauté (pas de clavier)'
} else {
    Write-Etape 'Configuration (recherche web, audio, messagerie) : quelques questions'
    & $ConfigPython (Join-Path $App 'configurer.py') '--installation'
    if ($LASTEXITCODE -eq 0) { $ConfigFaite = $true }
    else { Write-Info 'Réglages incomplets : tu pourras reprendre avec Configurer.bat.' }   # pas une erreur d'installation
}

Write-Host ''
if ($Erreurs.Count -eq 0 -and $Manquants -eq 0) {
    Write-Host 'Installation terminée.' -ForegroundColor Green
    if ($PourExe) { exit 0 }    # installateur .exe : la suite (ville, micro, clés) se fait dans l'accueil d'Athena
    Write-Host ''
    Write-Host 'Il reste à :'
    if (-not $ConfigFaite) { Write-Host '  - régler la recherche web, l''audio et la messagerie : double-clic sur Configurer.bat ;' }
    Write-Host '  - ouvrir app\config.toml : ta ville et ton prénom ;'
    Write-Host '  - si tu veux les mails ou l''agenda : voir la section « Secrets » du README ;'
    Write-Host '  - lancer Athena : le raccourci « Athena » du Bureau ou du menu Démarrer, ou Athena.bat.'
    exit 0
} else {
    Write-Host "Installation incomplète : $($Erreurs.Count) erreur(s), $Manquants élément(s) manquant(s)." -ForegroundColor Yellow
    foreach ($E in $Erreurs) { Write-Host "  - $E" -ForegroundColor Yellow }
    Write-Host ''
    Write-Host 'Corrige le problème puis relance le script : ce qui est déjà installé ne sera pas retéléchargé.'
    exit 1
}
