@echo off
rem Lance les tests d Athena (dossier tests). Ils ne touchent ni a ta configuration, ni a tes fichiers, ni au reseau.
cd /d "%~dp0"
set "PY=%~dp0..\venv\Scripts\python.exe"
if not exist "%PY%" (
  echo L environnement Python d Athena est introuvable : lance d abord Installer.bat.
  pause
  exit /b 1
)
"%PY%" -c "import pytest" 2>nul || (
  echo Installation de pytest, l outil qui lance les tests...
  "%PY%" -m pip install -r requirements-dev.txt
)
"%PY%" -m pytest %*
echo.
pause
