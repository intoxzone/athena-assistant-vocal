"""Ce qui change entre Windows et Linux, réuni ici : le reste d'Athena passe par ces fonctions au lieu de tester le système lui-même.

Sous Windows, chaque fonction fait exactement ce que faisait le code d'avant (rien ne change pour une installation existante).
Linux visé : Ubuntu 26.04 avec le bureau GNOME (les autres bureaux suivent les mêmes standards : xdg-open, fichiers .desktop).
"""
import os
import shutil
import subprocess
import sys
import tempfile

WINDOWS = sys.platform == "win32"
LINUX = sys.platform.startswith("linux")
NOM = "Windows" if WINDOWS else ("Linux" if LINUX else sys.platform)

# Mots des textes affichés (interface, journal) qui changent selon le système.
if WINDOWS:
    DEFAUT = "de Windows"                       # « Par défaut de Windows », « la sortie par défaut de Windows »
    COFFRE = "le coffre de Windows"
    COMPTE = "ton compte Windows"
    AUTRE_SESSION = "une autre session Windows"
    VARIABLE = "variable de Windows"
    EXPLORATEUR = "l'Explorateur"
    INSTALLATEUR = "Installer.bat"
    ANCIENNES_CLES = "Une clé créée avant avec setx ou Configurer.bat continue de marcher ; une clé enregistrée ici passe avant elle."
else:
    DEFAUT = "du système"
    COFFRE = "le trousseau du système"
    COMPTE = "ton compte utilisateur"
    AUTRE_SESSION = "une autre session"
    VARIABLE = "variable d'environnement"
    EXPLORATEUR = "le gestionnaire de fichiers"
    INSTALLATEUR = "install.sh"
    ANCIENNES_CLES = ("Une clé définie dans une variable d'environnement (ATHENA_…) continue de marcher ; "
                      "une clé enregistrée ici passe avant elle.")

# Sous Windows : console des sous-programmes cachée (whisper-server, PowerShell…). Ailleurs : 0, sans effet.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


SERVICE_DIRS = ("/etc/systemd/system", "/lib/systemd/system", "/usr/lib/systemd/system")


def system_service(name):
    """Linux : un service systemd de ce nom est-il installé ? (le script officiel d'Ollama crée « ollama.service »). Toujours faux sous Windows."""
    if not LINUX: return False
    return any(os.path.isfile(os.path.join(d, name + ".service")) for d in SERVICE_DIRS)


def exe(name):
    """Nom d'un programme sur ce système : « whisper-server » → « whisper-server.exe » sous Windows."""
    return name + ".exe" if WINDOWS and not name.lower().endswith(".exe") else name


def venv_python(root, gui=False):
    """Python du venv d'Athena (`root` = dossier principal, celui qui contient venv). gui=True : sans console sous Windows (pythonw)."""
    if WINDOWS: return os.path.join(root, "venv", "Scripts", "pythonw.exe" if gui else "python.exe")
    return os.path.join(root, "venv", "bin", "python")


def open_target(target):
    """Ouvre une adresse web, un fichier ou un dossier avec le programme choisi par le système. Lève OSError en cas d'échec."""
    if WINDOWS:
        os.startfile(target)
        return
    opener = shutil.which("xdg-open")
    if not opener: raise OSError("xdg-open introuvable")
    subprocess.Popen([opener, target], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     close_fds=True, start_new_session=True)


def detached_kwargs():
    """Options de subprocess.Popen pour un programme qui doit rester lancé après Athena, sans fenêtre."""
    if WINDOWS:
        return {"creationflags": NO_WINDOW | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
    return {"start_new_session": True}


def temp_root():
    """Dossier temporaire sûr. Windows : %LOCALAPPDATA%\\Temp (pas %TEMP% : chemin abrégé « NOM~1 » si le nom de session a un accent)."""
    if WINDOWS:
        base = os.environ.get("LOCALAPPDATA")
        if base: return os.path.join(base, "Temp")
    return tempfile.gettempdir()


def user_variable(name):
    """Variable d'environnement du processus ; sous Windows, sinon relue dans le registre (HKCU\\Environment, là où `setx` l'écrit :
    Athena lancée par un raccourci ne reçoit pas toujours une variable créée après l'ouverture de la session)."""
    value = os.environ.get(name)
    if value: return value
    if not WINDOWS: return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, kind = winreg.QueryValueEx(key, name)
        if kind == winreg.REG_EXPAND_SZ: value = os.path.expandvars(value)
        return value if isinstance(value, str) and value else None
    except (ImportError, OSError):
        return None


def remove_user_variable(name):
    """Supprime une variable créée avec setx (Windows). Ailleurs : seulement celle du processus (Athena n'écrit dans aucun fichier
    de démarrage de la session). Retourne True si elle existait."""
    existed = bool(os.environ.pop(name, None))
    if not WINDOWS: return existed
    try:
        import ctypes
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, name)
        existed = True
        try: ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, ctypes.c_wchar_p("Environment"), 0x0002, 2000, None)
        except Exception: pass
    except (ImportError, OSError):
        pass
    return existed


def single_instance(name):
    """Signale qu'Athena est ouverte, tant que l'objet renvoyé est gardé. Windows : mutex (l'installateur le voit et demande de fermer
    Athena). Linux : fichier verrou dans le dossier de la session (pour une future installation ou mise à jour). None si impossible."""
    if WINDOWS:
        try:
            import ctypes
            return ctypes.windll.kernel32.CreateMutexW(None, False, name) or None
        except (AttributeError, OSError):
            return None
    try:
        import fcntl
        folder = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
        handle = open(os.path.join(folder, f"{name}.lock"), "a+")
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return None                       # déjà tenu par une autre Athena : elle reste la seule à le signaler
        return handle
    except (ImportError, OSError):
        return None


def left_button_down():
    """Bouton gauche de la souris enfoncé ? Sous Windows, demandé au système (pendant le déplacement d'une fenêtre, Qt ne le sait
    pas). Ailleurs : ce que Qt sait (le placement des fenêtres revient au bureau sous Wayland, on ne la redimensionne pas en cours)."""
    if WINDOWS:
        try:
            import ctypes
            return bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)
        except Exception:
            return False
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        return bool(QGuiApplication.mouseButtons() & Qt.LeftButton)
    except Exception:
        return False
