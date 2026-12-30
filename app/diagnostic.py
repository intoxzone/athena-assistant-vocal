"""Diagnostic d'Athena : vérifie l'installation et écrit un rapport à joindre à un signalement (issue GitHub).

Utilisation : double-clic sur Diagnostic.bat (dans le dossier principal, à côté de Installer.bat).
Le rapport est écrit dans diagnostic.txt (même dossier) puis ouvert dans le Bloc-notes.

Ce script ne change RIEN : il ne lance pas Ollama, n'enregistre rien au micro, ne fait aucune recherche web
(donc ne consomme aucun crédit Brave ni Tavily) et n'écrit que diagnostic.txt.
Le rapport ne contient ni clé, ni mot de passe, ni adresse web, ni adresse mail, ni nom de session Windows,
ni les phrases dictées : seulement l'état de l'installation et les lignes d'erreur du journal, nettoyées.

Il n'utilise que la bibliothèque standard de Python au démarrage : il marche même si l'installation est incomplète.
"""
import contextlib
import datetime
import glob
import importlib
import importlib.metadata
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.request

import plateforme                                          # bibliothèque standard seulement (Windows ou Linux)

HERE = os.path.dirname(os.path.abspath(__file__))          # dossier « app »
ROOT = os.path.dirname(HERE)                                # dossier principal (Installer.bat, venv, whisper…)
REPORT = os.path.join(ROOT, "diagnostic.txt")
LOG = os.path.join(ROOT, "athena.log")
sys.path.insert(0, HERE)

OK, WARN, FAIL, INFO = "ok", "warn", "fail", "info"
URL_EXEMPLE_SEARX = "ton-searxng.exemple.fr"   # adresse fictive de config.exemple.toml (comme configurer.URL_EXEMPLE) : pas un vrai serveur
TAGS = {OK: "[OK]", WARN: "[!] ", FAIL: "[X] ", INFO: "    "}
# Mémoire graphique demandée par les modèles proposés à l'installation (mesurée, contexte 4096 compris).
MODEL_VRAM = {"9b": 6.4, "4b": 3.6}

_couleurs = False
VERT, JAUNE, ROUGE, GRIS, ORANGE, GRAS = "32", "33", "31", "90", "38;5;202", "1"


def activer_couleurs():
    """Couleurs seulement dans une vraie console qui les accepte (et pas si la variable NO_COLOR existe)."""
    global _couleurs
    if not sys.stdout.isatty() or os.environ.get("NO_COLOR"): return
    if not plateforme.WINDOWS:                       # les terminaux Linux comprennent les couleurs
        _couleurs = True
        return
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        k.GetStdHandle.restype = wintypes.HANDLE
        sortie, mode = wintypes.HANDLE(k.GetStdHandle(-11)), wintypes.DWORD()
        _couleurs = bool(k.GetConsoleMode(sortie, ctypes.byref(mode)) and k.SetConsoleMode(sortie, mode.value | 0x0004))
    except Exception:
        _couleurs = False


def teinte(texte, *styles):
    return f"\x1b[{';'.join(styles)}m{texte}\x1b[0m" if _couleurs else str(texte)


# --- Nettoyage : rien de personnel dans le rapport ---------------------------------------------------------------

_secrets_connus = set()          # textes à masquer partout (adresse du SearXNG, serveurs et identifiants des boîtes mail…)


def masquer(texte):
    """Retire du texte ce qui pourrait identifier l'utilisateur ou ses services."""
    texte = str(texte)
    for brut in sorted(_secrets_connus, key=len, reverse=True):
        if brut and len(brut) >= 4:
            texte = re.sub(re.escape(brut), "<masqué>", texte, flags=re.I)
    texte = re.sub(r"https?://[^\s\"'<>)\]]+", "<adresse web>", texte)
    texte = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "<adresse mail>", texte)
    profil = os.environ.get("USERPROFILE", "")
    if profil:
        texte = re.sub(re.escape(profil), r"C:\\Users\\<toi>", texte, flags=re.I)
    texte = re.sub(r"(?i)([a-z]:\\(?:users|utilisateurs)\\)[^\\\s\"']+", r"\1<toi>", texte)
    for var in ("USERNAME", "COMPUTERNAME"):
        nom = os.environ.get(var, "")
        if len(nom) >= 3:
            texte = re.sub(r"(?<![\w])" + re.escape(nom) + r"(?![\w])", "<toi>" if var == "USERNAME" else "<PC>", texte, flags=re.I)
    return texte


def secrets_de_la_config():
    """Lit app\\config.toml sans le moteur (qui peut ne pas se charger) pour masquer l'adresse du SearXNG, les serveurs
    et identifiants mail et le prénom partout dans le rapport, même dans les lignes du journal."""
    try:
        import tomllib
        with open(os.path.join(HERE, "config.toml"), "rb") as f:
            cfg = tomllib.load(f)
    except Exception:
        return
    def ajouter(val):
        if isinstance(val, str) and val.strip():
            val = val.strip().rstrip("/")
            _secrets_connus.add(val)
            hote = re.sub(r"^[a-z]+://", "", val, flags=re.I).split("/")[0].split(":")[0]
            if "." in hote: _secrets_connus.add(hote)
    rech = cfg.get("recherche") if isinstance(cfg.get("recherche"), dict) else {}
    ajouter(rech.get("url")); ajouter(rech.get("utilisateur"))
    ecoute = cfg.get("ecoute") if isinstance(cfg.get("ecoute"), dict) else {}
    ajouter(ecoute.get("prenom"))
    comptes = (cfg.get("mails") or {}).get("comptes") if isinstance(cfg.get("mails"), dict) else None
    for acc in (comptes or {}).values() if isinstance(comptes, dict) else []:
        if isinstance(acc, dict):
            for k in ("serveur", "utilisateur", "nom", "webmail"):
                ajouter(acc.get(k))


# --- Collecte des résultats ---------------------------------------------------------------------------------------

def sous_linux(texte):
    """Sous Linux, les conseils écrits pour Windows citent les bons outils (install.sh, chemins avec « / »)."""
    if plateforme.WINDOWS or not texte: return texte
    for avant, apres in (("relance Installer.bat ou Configurer.bat", "relance install.sh"), ("Installer.bat", "install.sh"),
                         ("lance Configurer.bat", "ouvre les réglages d'Athena (⚙ > Clés et services)"),
                         ("avec Configurer.bat", "dans les réglages d'Athena"), ("Configurer.bat", "les réglages d'Athena (⚙)"),
                         ("app\\config.toml", "app/config.toml"), ("Paramètres Windows > Confidentialité > Microphone", "Paramètres > Son du bureau"),
                         ("défaut de Windows", "défaut du système"), ("celui de Windows", "celui du système"),
                         ("Coffre de Windows", "Coffre du système (trousseau)")):
        texte = texte.replace(avant, apres)
    return texte


def pour_ce_systeme(ligne):
    """Une ligne de requirements.txt vaut-elle sur ce système ? (marqueur « ; sys_platform == "linux" » ou « != "win32" »)."""
    m = re.search(r';\s*sys_platform\s*(==|!=)\s*["\']([\w]+)["\']', ligne)
    if not m: return True
    egal = sys.platform == m.group(2)
    return egal if m.group(1) == "==" else not egal


def lire_fichier(chemin):
    try:
        with open(chemin, encoding="utf-8", errors="replace") as f: return f.read()
    except OSError:
        return ""


class Rapport:
    def __init__(self):
        self.sections = []           # [(titre, [(état, texte, conseil)])]

    def section(self, titre):
        self.sections.append((titre, []))
        print("\n  " + teinte(titre, ORANGE, GRAS))

    def ligne(self, etat, texte, conseil=""):
        texte, conseil = masquer(sous_linux(texte)), masquer(sous_linux(conseil))
        self.sections[-1][1].append((etat, texte, conseil))
        couleur = {OK: VERT, WARN: JAUNE, FAIL: ROUGE, INFO: GRIS}[etat]
        print(f"  {teinte(TAGS[etat], couleur, GRAS)} {texte if etat != INFO else teinte(texte, GRIS)}")
        if conseil:
            print(f"       {teinte('→ ' + conseil, GRIS)}")

    def compte(self, etat):
        return sum(1 for _, lignes in self.sections for e, _, _ in lignes if e == etat)

    def problemes(self):
        return [(e, t, c) for _, lignes in self.sections for e, t, c in lignes if e in (FAIL, WARN)]


def version_athena():
    """Numéro de version lu dans le badge du README (dossier « app » ou dossier principal)."""
    for chemin in (os.path.join(HERE, "README.md"), os.path.join(ROOT, "README.md")):
        try:
            with open(chemin, encoding="utf-8") as f:
                m = re.search(r"badge/version-([0-9][0-9.]*)", f.read())
            if m: return m.group(1)
        except OSError:
            continue
    return "inconnue"


def taille(chemin):
    try: return os.path.getsize(chemin)
    except OSError: return -1


def go(octets):
    return f"{octets / 1024 ** 3:.1f} Go"


def mo(octets):
    return f"{octets / 1024 ** 2:.0f} Mo"


def http_json(url, timeout=3):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def powershell(commande, timeout=20):
    """Lance une petite commande PowerShell cachée et renvoie sa sortie (texte vide en cas d'échec)."""
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", commande],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


# --- Les vérifications --------------------------------------------------------------------------------------------

def nom_processeur():
    if not plateforme.WINDOWS:
        m = re.search(r"^model name\s*:\s*(.+)$", lire_fichier("/proc/cpuinfo"), re.M)
        return " ".join(m.group(1).split()) if m else (platform.processor() or "inconnu")
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as cle:
            return " ".join(str(winreg.QueryValueEx(cle, "ProcessorNameString")[0]).split())
    except (ImportError, OSError):
        return platform.processor() or "inconnu"


def memoire_vive():
    if not plateforme.WINDOWS:
        m = re.search(r"^MemTotal:\s*(\d+)\s*kB", lire_fichier("/proc/meminfo"), re.M)
        return f"{round(int(m.group(1)) / 1024 ** 2)} Go" if m else "inconnue"
    try:
        import ctypes

        class Etat(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        e = Etat(); e.dwLength = ctypes.sizeof(Etat)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e)):
            return f"{round(e.ullTotalPhys / 1024 ** 3)} Go"
    except Exception:
        pass
    return "inconnue"


def python_accepte(version):
    """Windows : Python 3.12 (celui que l'installateur pose). Linux : le Python du système, 3.11 ou plus (tomllib)."""
    v = tuple(version[:2])
    return v == (3, 12) if plateforme.WINDOWS else v >= (3, 11)


def verdict_python(version, venv_ok):
    """(niveau, texte, conseil) de la ligne « Python » du rapport."""
    texte = f"Python {version[0]}.{version[1]}.{version[2]}"
    if not python_accepte(version):
        if plateforme.WINDOWS:
            return FAIL, texte + " : Athena a besoin de Python 3.12", "Relance Installer.bat, il installe Python 3.12."
        return FAIL, texte + " : Athena a besoin de Python 3.11 ou plus récent", "Mets à jour ton système, puis relance install.sh."
    if venv_ok:
        return OK, texte + " (environnement d'Athena)", ""
    return WARN, texte + " (hors de l'environnement d'Athena)", "L'environnement Python d'Athena (dossier venv) est absent : relance Installer.bat."


def verifier_systeme(r):
    r.section("Système")
    r.ligne(INFO, f"Athena {version_athena()} · rapport du {datetime.datetime.now():%d/%m/%Y %H:%M}")
    if plateforme.WINDOWS:
        win = platform.win32_ver()
        build = win[1] if len(win) > 1 else ""
        nom = "Windows 11" if build and build.split(".")[-1].isdigit() and int(build.split(".")[-1]) >= 22000 else f"Windows {platform.release()}"
        r.ligne(OK, f"{nom} (version {build or 'inconnue'})")
    elif plateforme.LINUX:
        m = re.search(r'^PRETTY_NAME="?([^"\n]+)"?', lire_fichier("/etc/os-release"), re.M)
        r.ligne(OK, f"{m.group(1) if m else 'Linux'} (noyau {platform.release()})")
        bureau, session = os.environ.get("XDG_CURRENT_DESKTOP", ""), os.environ.get("XDG_SESSION_TYPE", "")
        r.ligne(INFO, f"Bureau : {bureau or 'inconnu'} · affichage : {session or 'inconnu'}")
    else:
        r.ligne(FAIL, f"Système {platform.system()} {platform.release()}", "Athena fonctionne sous Windows 10 ou 11, et sous Linux (Ubuntu).")
    venv_ok = os.path.normcase(os.path.dirname(os.path.abspath(sys.executable))) == os.path.normcase(os.path.dirname(plateforme.venv_python(ROOT)))
    r.ligne(*verdict_python(sys.version_info, venv_ok))
    r.ligne(INFO, f"Processeur : {nom_processeur()} · {os.cpu_count() or '?'} fils d'exécution · mémoire vive {memoire_vive()}")
    try:
        libre = shutil.disk_usage(ROOT).free
        r.ligne(OK if libre > 5 * 1024 ** 3 else WARN, f"Place libre sur le disque d'Athena : {go(libre)}",
                "" if libre > 5 * 1024 ** 3 else "Moins de 5 Go libres : un téléchargement de modèle peut échouer.")
    except OSError:
        pass
    r.ligne(INFO, f"Dossier d'Athena : {ROOT}")
    if not ROOT.isascii():
        r.ligne(INFO, "Le chemin contient des accents ou des caractères spéciaux (géré depuis la version 0.9.2).")
    if "onedrive" in ROOT.lower():
        r.ligne(WARN, "Athena est dans un dossier OneDrive",
                "La synchronisation peut bloquer ou abîmer les gros modèles : déplace Athena hors de OneDrive (par exemple C:\\Athena).")


def memoire_graphique_linux():
    """Linux : noms par lspci ; mémoire des cartes AMD par /sys (mem_info_vram_total), des cartes NVIDIA par nvidia-smi."""
    cartes = []
    try:
        sortie = subprocess.run(["lspci", "-mm"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        sortie = ""
    for ligne in sortie.splitlines():
        champs = re.findall(r'"([^"]*)"', ligne)
        if len(champs) >= 3 and re.search(r"VGA|3D|Display", champs[0]):
            cartes.append([f"{champs[1]} {champs[2]}".strip(), None, ""])
    vram = []
    for dossier in sorted(glob.glob("/sys/class/drm/card[0-9]*/device")):
        brut = lire_fichier(os.path.join(dossier, "mem_info_vram_total")).strip()
        if brut.isdigit() and int(brut) > 0:
            try:
                pilote = os.path.basename(os.readlink(os.path.join(dossier, "driver")))
            except OSError:
                pilote = ""
            vram.append((round(int(brut) / 1024 ** 3, 1), pilote))
    try:
        nv = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
                            capture_output=True, text=True, timeout=10).stdout
        for ligne in nv.splitlines():
            p = [x.strip() for x in ligne.split(",")]
            if len(p) == 3 and p[1].isdigit(): cartes.append([p[0], round(int(p[1]) / 1024, 1), p[2]])
    except (OSError, subprocess.SubprocessError):
        pass
    sans = [c for c in cartes if c[1] is None and re.search(r"AMD|ATI|Radeon", c[0], re.I)]
    for carte, (mem, pilote) in zip(sans, vram):
        carte[1] = mem
        if pilote and not carte[2]: carte[2] = pilote
    return [tuple(c) for c in cartes]


def memoire_graphique():
    """[(nom, mémoire en Go ou None, version du pilote)] des cartes graphiques présentes.
    La mémoire vient du registre (HardwareInformation.qwMemorySize) : Win32_VideoController plafonne à 4 Go."""
    if not plateforme.WINDOWS: return memoire_graphique_linux()
    cartes = []
    sortie = powershell("Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name + '|' + $_.DriverVersion }")
    for ligne in sortie.splitlines():
        if "|" in ligne:
            nom, pilote = ligne.split("|", 1)
            cartes.append([nom.strip(), None, pilote.strip()])
    try:
        import winreg
        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as cle:
            for i in range(winreg.QueryInfoKey(cle)[0]):
                try:
                    with winreg.OpenKey(cle, winreg.EnumKey(cle, i)) as sous:
                        desc = str(winreg.QueryValueEx(sous, "DriverDesc")[0])
                        octets = winreg.QueryValueEx(sous, "HardwareInformation.qwMemorySize")[0]
                except OSError:
                    continue
                for carte in cartes:
                    if carte[0] == desc and isinstance(octets, int) and octets > 0:
                        carte[1] = max(carte[1] or 0, round(octets / 1024 ** 3, 1))
    except ImportError:
        pass
    return [tuple(c) for c in cartes]


def verifier_carte(r, modele):
    r.section("Carte graphique")
    cartes = memoire_graphique()
    if not cartes:
        r.ligne(WARN, "Carte graphique non détectée", "Sans carte graphique, le modèle tourne sur le processeur : compte 15 à 30 secondes par réponse.")
        return
    for nom, mem, pilote in cartes:
        r.ligne(INFO, f"{nom} · mémoire {f'{mem} Go' if mem else 'inconnue'} · pilote {pilote or 'inconnu'}")
    meilleure = max((m for _, m, _ in cartes if m), default=0)
    besoin = next((v for k, v in MODEL_VRAM.items() if k in modele.lower()), None)
    if besoin is None:
        r.ligne(INFO, f"Modèle « {modele} » : besoin en mémoire graphique non connu de ce diagnostic.")
    elif not meilleure:
        r.ligne(WARN, f"Mémoire graphique inconnue : impossible de dire si « {modele} » (~{besoin} Go) tient dessus.")
    elif meilleure >= besoin + 1:
        r.ligne(OK, f"« {modele} » (~{besoin} Go) tient dans {meilleure} Go de mémoire graphique.")
    elif meilleure >= besoin:
        r.ligne(WARN, f"« {modele} » (~{besoin} Go) tient tout juste dans {meilleure} Go",
                "Ferme les jeux et les logiciels d'enregistrement (OBS…) pendant qu'Athena tourne.")
    else:
        conseil = "Choisis « qwen3.5:4b » (modele dans [llm] de app\\config.toml, puis relance Installer.bat)." if "9b" in modele else \
                  "Le modèle tournera en partie sur le processeur : réponses plus lentes."
        r.ligne(FAIL, f"« {modele} » (~{besoin} Go) ne tient pas dans {meilleure} Go de mémoire graphique", conseil)


def verifier_bibliotheques(r):
    """Paquets de requirements.txt installés, puis vrai import des plus délicats (modules natifs)."""
    r.section("Installation")
    manquants = []
    try:
        with open(os.path.join(HERE, "requirements.txt"), encoding="utf-8") as f:
            paquets = [re.split(r"[<>=!~ ;\[]", l.strip(), 1)[0] for l in f if l.strip() and not l.startswith("#") and pour_ce_systeme(l)]
    except OSError:
        paquets = []
    for nom in paquets:
        try:
            importlib.metadata.version(nom)
        except importlib.metadata.PackageNotFoundError:
            manquants.append(nom)
    if manquants:
        r.ligne(FAIL, f"Bibliothèques Python manquantes : {', '.join(manquants)}", "Relance Installer.bat (il installe ce qui manque).")
    elif paquets:
        r.ligne(OK, f"Bibliothèques Python : les {len(paquets)} de requirements.txt sont installées")
    for module, nom in (("onnxruntime", "onnxruntime (voix et détection de fin de phrase)"), ("PySide6.QtWidgets", "PySide6 (fenêtre)"),
                        ("sounddevice", "sounddevice (micro et haut-parleurs)"), ("vosk", "Vosk (mot de réveil)"), ("kokoro_onnx", "Kokoro (voix)")):
        if module.split(".")[0] in [m.lower().replace("-", "_") for m in manquants] or module == "PySide6.QtWidgets" and "PySide6-Essentials" in manquants:
            continue
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                importlib.import_module(module)
        except Exception as e:
            r.ligne(FAIL, f"{nom} ne se charge pas : {type(e).__name__}: {str(e)[:160]}",
                    "Souvent un composant Visual C++ manquant : relance Installer.bat.")
    if not plateforme.WINDOWS: return                        # composants Visual C++ : Windows seulement
    dll = [d for d in ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll", "vcomp140.dll")
           if not os.path.isfile(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", d))]
    r.ligne(FAIL if dll else OK, "Composants Visual C++ " + (f"manquants : {', '.join(dll)}" if dll else "présents"),
            "Relance Installer.bat (il les installe)." if dll else "")


def verifier_modeles(r, eng):
    """Fichiers des modèles locaux (chemins de config.toml si elle les change)."""
    g = (lambda nom, defaut: getattr(eng, nom, defaut)) if eng else (lambda nom, defaut: defaut)
    fichiers = [
        ("Whisper (programme)", g("WHISPER_SERVER_BIN", os.path.join(ROOT, "whisper-cpu", "whisper-server.exe")), 100_000),
        ("Whisper (modèle)", g("WHISPER_MODEL", os.path.join(ROOT, "whisper", "ggml-small-q5_1.bin")), 100 * 1024 ** 2),
        ("Kokoro (voix)", g("KOKORO_MODEL", os.path.join(ROOT, "kokoro", "kokoro-v1.0.onnx")), 250 * 1024 ** 2),
        ("Kokoro (timbres)", g("KOKORO_VOICES", os.path.join(ROOT, "kokoro", "voices-v1.0.bin")), 5 * 1024 ** 2),
        ("Silero (fin de phrase)", g("SILERO_MODEL", os.path.join(ROOT, "silero", "silero_vad.onnx")), 500_000),
    ]
    for nom, chemin, minimum in fichiers:
        t = taille(chemin)
        if t < 0:
            r.ligne(FAIL, f"{nom} introuvable : {chemin}", "Relance Installer.bat (il télécharge ce qui manque).")
        elif t < minimum:
            r.ligne(FAIL, f"{nom} incomplet ({mo(t)}) : {chemin}", "Téléchargement interrompu : supprime ce fichier puis relance Installer.bat.")
        else:
            r.ligne(OK, f"{nom} : {mo(t)}")
    vosk = g("VOSK_MODEL", os.path.join(ROOT, "vosk", "vosk-model-small-fr-0.22"))
    manque = [d for d in ("am", "conf", "graph") if not os.path.isdir(os.path.join(vosk, d))]
    if not os.path.isdir(vosk):
        r.ligne(FAIL, f"Vosk (mot de réveil) introuvable : {vosk}", "Relance Installer.bat.")
    elif manque:
        r.ligne(FAIL, f"Vosk (mot de réveil) incomplet (il manque : {', '.join(manque)})", "Supprime le dossier vosk puis relance Installer.bat.")
    else:
        r.ligne(OK, "Vosk (mot de réveil) : complet")


def charger_moteur(r):
    """Importe engine.py (qui lit config.toml) en récupérant ses messages [Config]. None si impossible."""
    r.section("Configuration")
    sortie = io.StringIO()
    try:
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):
            import engine
    except Exception as e:
        r.ligne(FAIL, f"Le moteur d'Athena ne se charge pas : {type(e).__name__}: {str(e)[:200]}",
                "Une bibliothèque manque ou est abîmée : relance Installer.bat.")
        return None
    proteger_coffre()
    url = (getattr(engine, "SEARX_URL", "") or "").strip()
    if url:
        _secrets_connus.add(url.rstrip("/"))
        _secrets_connus.add(re.sub(r"^https?://", "", url).split("/")[0])
    _secrets_connus.add(getattr(engine, "SEARX_USER", "") or "")
    for acc in (getattr(engine, "MAIL_ACCOUNTS", {}) or {}).values():
        if isinstance(acc, dict):
            for k in ("serveur", "utilisateur", "nom", "webmail"):
                _secrets_connus.add(str(acc.get(k, "") or ""))
    _secrets_connus.add(getattr(engine, "USER_NAME", "") or "")
    lignes = [l for l in sortie.getvalue().splitlines() if l.strip()]
    if not os.path.isfile(engine.CONFIG_PATH):
        r.ligne(WARN, "app\\config.toml absent : Athena utilise les valeurs par défaut", "Relance Installer.bat ou Configurer.bat pour le créer.")
    for l in lignes:
        if "chargé" in l and "réglage" in l:
            r.ligne(OK, l.replace("[Config] ", ""))
        elif l.startswith("[Config]") and "config.toml absent" not in l:
            r.ligne(WARN, l.replace("[Config] ", ""), "Corrige cette ligne dans app\\config.toml (Athena garde sinon la valeur par défaut).")
    try:
        with open(engine.CONFIG_PATH, "rb") as f:
            if f.read(3) == b"\xef\xbb\xbf":
                r.ligne(FAIL, "config.toml commence par un BOM : Athena ne peut pas le lire",
                        "Ouvre-le dans le Bloc-notes, puis Enregistrer sous… avec l'encodage « UTF-8 » (pas « UTF-8 avec BOM »).")
    except OSError:
        pass
    r.ligne(INFO, f"Modèle de langage choisi : {engine.MODEL_NAME}")
    return engine


def verifier_ollama(r, eng):
    r.section("Ollama (modèle de langage)")
    modele = getattr(eng, "MODEL_NAME", "qwen3.5:9b")
    exe = ""
    if eng:
        try: exe = eng.find_ollama()
        except Exception: exe = ""
    r.ligne(OK if exe else FAIL, f"Programme Ollama {'trouvé' if exe else 'introuvable'}" + (f" : {exe}" if exe else ""),
            "" if exe else "Relance Installer.bat (il installe Ollama), ou indique son chemin dans [llm] ollama_exe de app\\config.toml.")
    base = "http://127.0.0.1:11434"
    if eng:
        m = re.match(r"(https?://[^/]+)", getattr(eng, "OLLAMA_URL", "") or "")
        if m and "localhost" in m.group(1): base = m.group(1).replace("localhost", "127.0.0.1")
        elif m: base = m.group(1)
    try:
        version = http_json(base + "/api/version").get("version", "?")
    except Exception:
        r.ligne(INFO, "Le serveur Ollama ne tourne pas en ce moment (normal si Athena est fermée : elle le lance elle-même).")
        r.ligne(INFO, "Pour vérifier le modèle et la carte graphique : ouvre Athena, pose une question, puis relance ce diagnostic.")
        return
    r.ligne(OK, f"Serveur Ollama lancé (version {version})")
    try:
        noms = [m.get("name", "") for m in http_json(base + "/api/tags").get("models", [])]
    except Exception:
        noms = []
    voulu = modele if ":" in modele else modele + ":latest"
    if voulu in noms or modele in noms:
        r.ligne(OK, f"Modèle « {modele} » téléchargé")
    else:
        r.ligne(FAIL, f"Modèle « {modele} » absent d'Ollama" + (f" (présents : {', '.join(noms)})" if noms else ""),
                "Relance Installer.bat (il le télécharge), ou tape : ollama pull " + modele)
    try:
        charges = http_json(base + "/api/ps").get("models", [])
    except Exception:
        charges = []
    for m in charges:
        total, vram = m.get("size", 0) or 0, m.get("size_vram", 0) or 0
        if not total: continue
        part = round(100 * vram / total)
        etat = OK if part >= 99 else WARN if part >= 50 else FAIL
        conseil = "" if etat == OK else ("Le modèle ne tient pas entièrement dans la carte graphique : réponses plus lentes. "
                                         "Ferme les jeux et OBS, ou choisis « qwen3.5:4b ».")
        r.ligne(etat, f"« {m.get('name', '?')} » chargé : {part} % sur la carte graphique ({go(vram)} sur {go(total)})", conseil)
    if not charges:
        r.ligne(INFO, "Aucun modèle chargé en ce moment (il se charge à la première question).")


DB_FILE = os.path.join(HERE, "athena.db")
OLD_JSON = ("prefs.json", "usage.json", "veille_vue.json", "reminders.json", "routines.json", "history.json")


def base_lecture():
    """Connexion en LECTURE SEULE à athena.db (le diagnostic n'écrit jamais dedans), ou None si elle n'existe pas ou ne s'ouvre pas."""
    if not os.path.isfile(DB_FILE): return None
    import sqlite3
    try:
        # base fermée proprement (pas de journal -wal) : « immutable », aucun fichier créé à côté ; sinon lecture seule normale
        mode = "mode=ro" if os.path.exists(DB_FILE + "-wal") else "immutable=1"
        return sqlite3.connect("file:" + DB_FILE.replace("\\", "/") + "?" + mode, uri=True, timeout=3)
    except sqlite3.Error:
        return None


def cles_enregistrees():
    """Noms des clés gardées dans Athena (table `secrets`), lus en lecture seule ; jamais leur valeur."""
    c = base_lecture()
    if c is None: return set()
    try:
        return {row[0] for row in c.execute("SELECT name FROM secrets")}
    except Exception:
        return set()
    finally:
        c.close()


def proteger_coffre():
    """Le diagnostic n'ouvre jamais la base en écriture ni ne déchiffre une clé : « définie » suffit."""
    try:
        import cles
    except Exception:
        return
    noms = cles_enregistrees()
    cles.read = lambda name: "définie" if name in noms else None
    cles.stored = lambda name: name in noms


def choix_audio():
    """Micro et sortie choisis dans Athena, lus sans rien modifier (base en lecture seule, sinon l'ancien prefs.json)."""
    c = base_lecture()
    if c is not None:
        try:
            row = c.execute("SELECT value FROM kv WHERE ns = 'prefs' AND key = 'audio'").fetchone()
            return json.loads(row[0]) if row else {}
        except Exception:
            return {}
        finally:
            c.close()
    try:
        with open(os.path.join(HERE, "prefs.json"), encoding="utf-8") as f:
            return json.load(f).get("audio") or {}
    except Exception:
        return {}


def verifier_base(r):
    r.section("Données d'Athena (athena.db)")
    anciens = [n for n in OLD_JSON if os.path.isfile(os.path.join(HERE, n))]
    abimes = sorted(n for n in os.listdir(HERE) if n.endswith(".bad") or ".db.bad-" in n) if os.path.isdir(HERE) else []
    c = base_lecture()
    if c is None:
        if os.path.isfile(DB_FILE):
            r.ligne(FAIL, "La base athena.db ne s'ouvre pas", "Ferme Athena et relance-la : une base abîmée est mise de côté et une neuve est créée.")
        else:
            r.ligne(INFO, "Base athena.db : pas encore créée (elle l'est au premier lancement d'Athena)")
        if anciens: r.ligne(INFO, f"Anciens fichiers qui seront importés au prochain lancement : {', '.join(anciens)}")
        return
    try:
        etat = c.execute("PRAGMA quick_check").fetchone()[0]
        schema = (c.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone() or ["?"])[0]
        r.ligne(OK if etat == "ok" else FAIL, f"Base athena.db : {mo(taille(DB_FILE)) if taille(DB_FILE) >= 1024 ** 2 else str(max(1, taille(DB_FILE) // 1024)) + ' Ko'}, {'en bon état' if etat == 'ok' else 'ABÎMÉE'} (schéma {schema})",
                "" if etat == "ok" else "Ferme Athena et relance-la : elle met la base abîmée de côté et en crée une neuve.")
        def compte(sql):
            try: return c.execute(sql).fetchone()[0]
            except Exception: return None
        convs, echanges = compte("SELECT count(*) FROM conversations"), compte("SELECT count(*) FROM turns")
        chiffres, rappels = compte("SELECT count(*) FROM turns WHERE enc = 1"), compte("SELECT count(*) FROM reminders")
        try:
            row = c.execute("SELECT value FROM kv WHERE ns = 'routines' AND key = 'liste'").fetchone()
            routines = len(json.loads(row[0])) if row else 0
        except Exception:
            routines = None
        nb = lambda v: "?" if v is None else str(v)
        r.ligne(INFO, f"Discussions : {nb(convs)} ({nb(echanges)} échanges, dont {nb(chiffres)} privés chiffrés) · rappels : {nb(rappels)} · routines : {nb(routines)}")
        secrets = compte("SELECT count(*) FROM secrets")
        if secrets: r.ligne(INFO, f"Clés et mots de passe enregistrés dans Athena (chiffrés) : {secrets}")
    except Exception as e:
        r.ligne(FAIL, f"Base athena.db illisible ({type(e).__name__})", "Ferme Athena et relance-la.")
    finally:
        c.close()
    if anciens: r.ligne(INFO, f"Anciens fichiers pas encore importés (ils le seront au prochain lancement) : {', '.join(anciens)}")
    migres = sorted(n for n in os.listdir(HERE) if n.endswith(".json.migre"))
    if migres: r.ligne(INFO, f"Anciens fichiers importés, gardés en sauvegarde : {len(migres)} (.json.migre)")
    if abimes: r.ligne(WARN, f"Fichiers abîmés mis de côté : {', '.join(abimes[:6])}", "Ils ne servent plus : tu peux les garder ou les supprimer.")
    if not plateforme.WINDOWS:                       # Linux : on regarde seulement où est la clé (rien n'est créé ni déchiffré)
        try:
            import coffre
            ou = coffre.etat()
        except Exception:
            ou = "aucune"
        r.ligne({"trousseau": OK, "fichier": WARN}.get(ou, INFO), "Coffre (chiffrement des échanges privés et des clés) : " + {
            "trousseau": "clé dans le trousseau du bureau", "fichier": "clé dans un fichier lisible par ton seul compte",
            "aucune": "pas encore créé (il le sera au premier enregistrement d'une clé)"}.get(ou, ou),
            "Aucun trousseau ne répondait : installe gnome-keyring, ou garde ce mode (moins protégé)." if ou == "fichier" else "")
        return
    try:
        import coffre
        ok = coffre.available() and coffre.unprotect(coffre.protect(b"essai")) == b"essai"
    except Exception:
        ok = False
    r.ligne(OK if ok else WARN, "Coffre de Windows (chiffrement des échanges privés et des clés) : " + ("disponible" if ok else "indisponible"),
            "" if ok else "Les échanges privés sont gardés sous forme de note neutre (rien en clair).")


def verifier_audio(r, eng):
    r.section("Audio")
    if not eng:
        r.ligne(INFO, "Non vérifié (le moteur d'Athena ne se charge pas).")
        return
    with contextlib.redirect_stdout(io.StringIO()):
        apps = eng.list_audio_devices()
    entrees, sorties = apps.get("input", []), apps.get("output", [])
    r.ligne(OK if entrees else FAIL, f"{len(entrees)} micro(s) trouvé(s)" + (f" : {', '.join(entrees[:6])}" if entrees else ""),
            "" if entrees else "Branche un micro, puis vérifie Paramètres Windows > Confidentialité > Microphone.")
    r.ligne(OK if sorties else FAIL, f"{len(sorties)} sortie(s) audio trouvée(s)" + (f" : {', '.join(sorties[:6])}" if sorties else ""))
    choix = choix_audio()                        # lu sans rien modifier (eng.load_prefs importerait l'ancien prefs.json dans la base)
    for cle, nom, liste in (("input", "Micro choisi", entrees), ("output", "Sortie choisie", sorties)):
        val = choix.get(cle)
        if not val:
            r.ligne(INFO, f"{nom} : défaut de Windows")
        elif val in liste:
            r.ligne(OK, f"{nom} : {val}")
        else:
            r.ligne(WARN, f"{nom} « {val} » n'est plus branché : Athena prendra celui de Windows",
                    "Rebranche-le, ou choisis-en un autre dans Athena (⚙ > Audio) ou avec Configurer.bat.")


def verifier_services(r, eng):
    r.section("Recherche web et services")
    if not eng:
        r.ligne(INFO, "Non vérifié (le moteur d'Athena ne se charge pas).")
        return
    defini = lambda var: bool(eng.get_secret(var))
    try:
        mode = eng.search_mode()
    except Exception:
        mode = ""
    reglage = str(getattr(eng, "SEARCH_PROVIDER", "auto"))
    r.ligne(OK if mode else WARN, f"Fournisseur de recherche : {mode or 'aucun'} (réglage : {reglage})",
            "" if mode else "Aucune recherche web possible : lance Configurer.bat pour ajouter une clé Brave ou Tavily.")
    oui = lambda b, f=True: ("définie" if f else "défini") if b else ("absente" if f else "absent")
    r.ligne(INFO, f"Clé Brave : {oui(defini(eng.BRAVE_KEY_ENV))} · clé Tavily : {oui(defini(eng.TAVILY_KEY_ENV))} · "
                  f"clé d'administration Brave : {oui(defini(getattr(eng, 'BRAVE_ADMIN_KEY_ENV', 'ATHENA_BRAVE_ADMIN_KEY')))}")
    if getattr(eng, "SEARX_URL", "") and URL_EXEMPLE_SEARX not in str(eng.SEARX_URL):
        r.ligne(OK if eng.searx_configured() else WARN, "SearXNG : adresse réglée, mot de passe " + oui(defini("ATHENA_SEARX_PASSWORD"), False),
                "" if eng.searx_configured() else "Le mot de passe (ATHENA_SEARX_PASSWORD) manque : lance Configurer.bat.")
    jooble_ok = defini(getattr(eng, "JOOBLE_KEY_ENV", "ATHENA_JOOBLE_KEY"))
    r.ligne(INFO, "Offres d'emploi : " + ("Jooble (clé définie), recherche web en secours" if jooble_ok and getattr(eng, "JOOBLE_ACTIVE", True)
                                          else "recherche web (pas de clé Jooble)" if not jooble_ok else "recherche web (Jooble désactivé dans config.toml)"))
    comptes = [a for a in (getattr(eng, "MAIL_ACCOUNTS", {}) or {}).values() if isinstance(a, dict)]
    if comptes:
        sans = sum(1 for a in comptes if not defini(a.get("mot_de_passe_env", "")))
        r.ligne(OK if not sans else WARN, f"Boîtes mail : {len(comptes)}" + (f", dont {sans} sans mot de passe défini" if sans else ""),
                "" if not sans else "Saisis son mot de passe dans Athena : ⚙ > Clés et services > Boîtes mail.")
    else:
        r.ligne(INFO, "Boîtes mail : aucune")
    try:
        import agenda
        jeton = os.path.isfile(agenda.TOKEN_PATH) or agenda.TOKEN_NAME in cles_enregistrees()
    except Exception:
        jeton = False
    cles = defini("ATHENA_GOOGLE_CLIENT_ID") and defini("ATHENA_GOOGLE_CLIENT_SECRET")
    if cles or jeton:
        r.ligne(OK if cles and jeton else WARN, f"Agenda Google : clés {'définies' if cles else 'absentes'}, accès {'autorisé' if jeton else 'pas encore autorisé'}",
                "" if cles and jeton else "Dans Athena : ⚙ > Clés et services > Agenda Google.")
    else:
        r.ligne(INFO, "Agenda Google : non utilisé")


_ERREUR = re.compile(r"(?i)erreur|impossible|échec|echec|introuvable|traceback|exception|error|refus|plant|absent|injoignable|failed|⚠")
_PRIVE = re.compile(r"(?i)^\s*(?:\[[\d:]+\]\s*)?\[(?:Whisper|LLM|Vous|Athena|Mails?|Agenda|Rappels?|Routine|Sources|Document|PDF)\][^\n]*[«'\"]")


def verifier_journal(r):
    r.section("Journal (athena.log)")
    try:
        with open(LOG, encoding="utf-8", errors="replace") as f:
            lignes = f.read().splitlines()[-3000:]
    except OSError:
        r.ligne(INFO, "Pas de journal : Athena n'a pas encore été lancée par son raccourci ou par Athena.bat.")
        return
    debuts = [i for i, l in enumerate(lignes) if "[Config]" in l and "config.toml" in l]
    if debuts:
        lignes = lignes[debuts[-1]:]                 # seulement le dernier lancement
        heure = re.match(r"\[([\d:]+)\]", lignes[0])
        r.ligne(INFO, f"Dernier lancement : {heure.group(1) if heure else 'heure inconnue'} ({len(lignes)} lignes depuis)")
    gardees, dans_trace = [], False
    for l in lignes:
        if l.lstrip().startswith("Traceback"):
            dans_trace = True
        if dans_trace or (_ERREUR.search(l) and not _PRIVE.search(l)):
            propre = re.sub(r"«[^»]*»", "«…»", l)                     # textes cités (recherches, phrases) masqués
            propre = re.sub(r"(→\s*)'[^']*'", r"\1'…'", propre)
            gardees.append(propre[:300])
        if dans_trace and l and not l.startswith((" ", "\t", "Traceback")):
            dans_trace = False                       # dernière ligne d'une trace d'erreur (le type de l'exception)
    if not gardees:
        r.ligne(OK, "Aucune erreur au dernier lancement")
        return
    r.ligne(WARN, f"{len(gardees)} ligne(s) d'erreur au dernier lancement (les 25 dernières ci-dessous)")
    for l in gardees[-25:]:
        r.ligne(INFO, l)


# --- Rapport ------------------------------------------------------------------------------------------------------

def ecrire_rapport(r):
    nb_fail, nb_warn = r.compte(FAIL), r.compte(WARN)
    out = ["Diagnostic d'Athena", "=" * 60,
           "Relis ce rapport avant de le publier : il ne devrait contenir ni clé, ni mot de passe, ni adresse,",
           "mais vérifie surtout les lignes du journal à la fin.", "",
           f"Bilan : {nb_fail} problème(s), {nb_warn} point(s) à surveiller.", ""]
    if r.problemes():
        out.append("À régler en priorité :")
        for e, t, c in sorted(r.problemes(), key=lambda p: p[0] != FAIL):
            out.append(f"  {TAGS[e]} {t}" + (f"\n        → {c}" if c else ""))
        out.append("")
    for titre, lignes in r.sections:
        out += ["", titre, "-" * len(titre)]
        for e, t, c in lignes:
            out.append(f"{TAGS[e]} {t}" + (f"\n      → {c}" if c else ""))
    texte = masquer("\n".join(out)) + "\n"
    with open(REPORT, "w", encoding="utf-8-sig") as f:
        f.write(texte)
    return nb_fail, nb_warn


def main():
    activer_couleurs()
    secrets_de_la_config()
    print("\n  " + teinte("Diagnostic d'Athena", ORANGE, GRAS) + teinte("  (ne change rien sur ton PC)", GRIS))
    r = Rapport()
    verifier_systeme(r)
    eng = charger_moteur(r)
    verifier_carte(r, getattr(eng, "MODEL_NAME", "qwen3.5:9b"))
    verifier_bibliotheques(r)
    verifier_modeles(r, eng)
    verifier_ollama(r, eng)
    verifier_audio(r, eng)
    verifier_services(r, eng)
    verifier_base(r)
    verifier_journal(r)
    nb_fail, nb_warn = ecrire_rapport(r)
    couleur = ROUGE if nb_fail else JAUNE if nb_warn else VERT
    print("\n  " + teinte(f"Bilan : {nb_fail} problème(s), {nb_warn} point(s) à surveiller.", couleur, GRAS))
    print(f"  Rapport enregistré dans : {REPORT}")
    print(teinte("  Pour signaler un problème : copie ce rapport dans une issue GitHub (relis-le avant).", GRIS))
    if "--sans-ouvrir" not in sys.argv:
        try: plateforme.open_target(REPORT)
        except OSError: pass


if __name__ == "__main__":
    main()
