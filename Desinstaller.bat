@echo off
rem Desinstalle Athena. Montre d'abord ce qui sera supprime et demande confirmation. Pour voir sans rien supprimer : Desinstaller.bat -Simulation
if not exist "%~dp0app\desinstaller.ps1" (
  echo Le dossier app est introuvable a cote de ce fichier.
  pause
  exit /b 1
)
rem Tout sur une seule ligne : ce fichier est lui-meme supprime pendant la desinstallation, cmd ne pourrait plus lire la suite.
cd /d "%SystemRoot%" & powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\desinstaller.ps1" %* & echo. & pause & exit
