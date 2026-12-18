@echo off
rem Lance Athena sans console (les messages vont dans athena.log, dans ce dossier). Pour voir les messages en direct : app\Athena-console.bat.
cd /d "%~dp0"
if not exist "%~dp0app\Athena.pyw" (
  echo Le dossier app est introuvable a cote de ce fichier.
  echo Si tu viens de telecharger le ZIP : fais d'abord un clic droit dessus, puis Extraire tout.
  pause
  exit /b 1
)
if not exist "%~dp0venv\Scripts\pythonw.exe" (
  echo Athena n'est pas encore installee : lance d'abord Installer.bat.
  pause
  exit /b 1
)
start "" "%~dp0venv\Scripts\pythonw.exe" "%~dp0app\Athena.pyw"
