@echo off
rem Regle la recherche web (SearXNG, Brave, Tavily) et l'audio d'Athena. Double-clic suffit.
cd /d "%~dp0"
if not exist "%~dp0app\configurer.py" (
  echo Le dossier app est introuvable a cote de ce fichier.
  echo Si tu viens de telecharger le ZIP : fais d'abord un clic droit dessus, puis Extraire tout.
  pause
  exit /b 1
)
if not exist "%~dp0venv\Scripts\python.exe" (
  echo Athena n'est pas encore installee : lance d'abord Installer.bat.
  pause
  exit /b 1
)
"%~dp0venv\Scripts\python.exe" "%~dp0app\configurer.py" %*
echo.
pause
