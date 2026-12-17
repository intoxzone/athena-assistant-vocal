@echo off
rem Installe les composants d'Athena (Whisper, Kokoro, Vosk, Silero, Python, modele Ollama). Double-clic suffit.
cd /d "%~dp0"
if not exist "%~dp0app\installer.ps1" (
  echo Le dossier app est introuvable a cote de ce fichier.
  echo Si tu viens de telecharger le ZIP : fais d'abord un clic droit dessus, puis Extraire tout.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\installer.ps1" %*
set "CODE=%ERRORLEVEL%"
echo.
pause
exit /b %CODE%
