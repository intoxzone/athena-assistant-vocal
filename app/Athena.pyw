"""Lance Athena SANS fenêtre de console (interface PySide6, ui_qt.py).

Utilisation : raccourci « Athena » (Athena.lnk, qui appelle pythonw.exe du venv avec ce fichier) ou double-clic sur ce fichier (il se relance avec le Python du venv).
Les messages qui s'affichaient dans la console vont dans le fichier athena.log (dans le dossier principal d'Athena, à côté de Installer.bat, ignoré par Git) :
ouvre-le si Athena ne démarre pas ou plante. Pour voir la console en direct, utilise Athena-console.bat.
"""
import os
import sys
import subprocess
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

# Un double-clic direct sur ce fichier utilise le Python « système » de Windows, qui n'a pas PySide6 : on se relance alors avec celui du venv.
import plateforme
VENV_PYTHONW = plateforme.venv_python(os.path.dirname(HERE), gui=True)      # D:\Athena\venv (à côté du dossier « app ») ; Linux : venv/bin/python
if (os.path.isfile(VENV_PYTHONW)
        and os.path.normcase(os.path.dirname(os.path.abspath(sys.executable))) != os.path.normcase(os.path.dirname(VENV_PYTHONW))):
    subprocess.Popen([VENV_PYTHONW, os.path.abspath(__file__)] + sys.argv[1:], cwd=HERE,
                     **({"creationflags": plateforme.NO_WINDOW} if plateforme.WINDOWS else {"start_new_session": True}))
    sys.exit(0)

# Sans console, print() et les erreurs n'iraient nulle part : on les écrit dans athena.log (1 Mo max, puis un seul ancien fichier gardé)
# Le journal est rangé dans le dossier principal (à côté de app\, Installer.bat…) : plus facile à trouver pour l'envoyer.
LOG = os.path.join(os.path.dirname(HERE), "athena.log")
try:
    for ancien in ("athena.log", "athena.log.old"):             # ancien emplacement (dans app\) : on le déplace une fois
        avant, apres = os.path.join(HERE, ancien), os.path.join(os.path.dirname(HERE), ancien)
        if os.path.exists(avant) and not os.path.exists(apres):
            os.replace(avant, apres)
    if os.path.exists(LOG) and os.path.getsize(LOG) > 1_000_000:
        os.replace(LOG, LOG + ".old")
    sys.stdout = sys.stderr = open(LOG, "a", encoding="utf-8", buffering=1)
    print(f"\n===== Lancement d'Athena : {datetime.datetime.now():%d/%m/%Y %H:%M:%S} =====")
    import faulthandler                  # si une bibliothèque en C plante (carte son, Qt…), Python écrit au moins où dans athena.log
    faulthandler.enable(file=sys.stderr, all_threads=True)
except OSError:
    pass

import logs
logs.install()                        # chaque ligne du journal commence par l'heure : [16:34:11] ...

import ui_qt

if "--verifier" in sys.argv:          # vérification sans ouvrir la fenêtre : « python Athena.pyw --verifier »
    print("[Lanceur] Imports OK (PySide6, ui_qt, engine).")
    sys.exit(0)

sys.exit(ui_qt.main())
