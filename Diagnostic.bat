@echo off
rem Verifie l installation d Athena et ecrit un rapport (diagnostic.txt) a joindre a un signalement. Ne change rien.
cd /d "%~dp0"
if not exist "%~dp0app\diagnostic.py" (
  echo Le dossier app est introuvable a cote de ce fichier.
  echo Si tu viens de telecharger le ZIP : fais d'abord un clic droit dessus, puis Extraire tout.
  pause
  exit /b 1
)
if exist "%~dp0venv\Scripts\python.exe" (
  "%~dp0venv\Scripts\python.exe" "%~dp0app\diagnostic.py" %*
) else (
  echo L environnement Python d Athena est absent : diagnostic partiel avec le Python de Windows.
  py -3.12 "%~dp0app\diagnostic.py" %* 2>nul || py "%~dp0app\diagnostic.py" %* 2>nul || (
    echo Python est introuvable : lance d abord Installer.bat.
  )
)
echo.
pause
