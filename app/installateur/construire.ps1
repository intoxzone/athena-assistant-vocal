<#
.SYNOPSIS
    Fabrique l'installateur Athena-Setup-<version>.exe avec Inno Setup 6 (installateur\athena.iss).

.PARAMETER Source
    Dossier qui a la forme du DEPOT PUBLIC : Athena.bat, Diagnostic.bat, README.md, LICENSE, NOTICE et app\.
    Par defaut : deux dossiers au-dessus de ce script (le depot public, ou la copie faite par GitHub).

.PARAMETER Sortie
    Dossier ou ecrire l'installateur. Par defaut : installateur\sortie (ignore par Git).

.PARAMETER Version
    Numero de version (x.y.z). Par defaut : celui du badge "version" du README.
#>
param([string]$Source = '', [string]$Sortie = '', [string]$Version = '')
$ErrorActionPreference = 'Stop'

if (-not $Source) { $Source = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path }
if (-not $Sortie) { $Sortie = Join-Path $PSScriptRoot 'sortie' }
foreach ($F in 'Athena.bat', 'Diagnostic.bat', 'README.md', 'LICENSE', 'NOTICE', 'app\engine.py', 'app\installer.ps1', 'app\assets\athena-qt.ico') {
    if (-not (Test-Path -LiteralPath (Join-Path $Source $F))) { throw "fichier manquant dans la source ($Source) : $F" }
}
if (-not $Version) {
    $Readme = [IO.File]::ReadAllText((Join-Path $Source 'README.md'))
    if ($Readme -match 'badge/version-([0-9]+\.[0-9]+\.[0-9]+)') { $Version = $Matches[1] }
    else { throw 'version introuvable dans le README (badge version-x.y.z)' }
}
if ($Version -notmatch '^[0-9]+\.[0-9]+\.[0-9]+$') { throw "version invalide : $Version" }

$Iscc = @((Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe'),
          (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'),
          (Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe')) | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
if (-not $Iscc) { $C = Get-Command ISCC.exe -ErrorAction SilentlyContinue; if ($C) { $Iscc = $C.Source } }
if (-not $Iscc) { throw 'Inno Setup 6 introuvable : winget install JRSoftware.InnoSetup' }

Write-Host "Inno Setup : $Iscc"
Write-Host "Source     : $Source"
Write-Host "Version    : $Version"
& $Iscc /Q "/DAppVersion=$Version" "/DSrc=$Source" "/DSortie=$Sortie" (Join-Path $PSScriptRoot 'athena.iss')
if ($LASTEXITCODE -ne 0) { throw "Inno Setup a echoue (code $LASTEXITCODE)" }
$Exe = Join-Path $Sortie "Athena-Setup-$Version.exe"
Write-Host "Installateur : $Exe ($([math]::Round((Get-Item $Exe).Length / 1MB, 1)) Mo)"
Write-Host "SHA-256      : $((Get-FileHash $Exe -Algorithm SHA256).Hash.ToLower())"
