"""Vérification des mises à jour d'Athena : versions publiées sur GitHub (dépôt public).

Une seule requête, en lecture : la liste des versions (https://api.github.com/repos/…/releases), sans compte ni clé,
avec un User-Agent générique (« Athena ») et aucune donnée personnelle. GitHub voit seulement l'adresse IP, comme
pour n'importe quelle page web. Les « préversions » comptent (toutes les versions d'Athena en sont), les brouillons non.

Le résultat est gardé dans athena.db (espace « maj ») : l'onglet « À propos » et la pastille de l'en-tête l'affichent
au lancement suivant sans redemander à GitHub. La vérification automatique a lieu au plus une fois par jour
(3 heures après un échec : pas d'Internet au démarrage…).

Le texte des nouveautés vient de GitHub : il est affiché en TEXTE SIMPLE (jamais interprété) et tronqué.

Installation d'une mise à jour (installation faite avec l'installateur .exe seulement) : l'installateur de la version
(Athena-Setup-<version>.exe, attaché à la version par GitHub) est téléchargé dans %LOCALAPPDATA%\\Temp\\Athena-maj,
son empreinte SHA-256 est comparée à celle que donne GitHub (champ « digest », sinon le fichier .sha256 attaché) :
sans empreinte, ou si elle diffère, RIEN n'est lancé. Puis un petit PowerShell caché attend la fermeture d'Athena,
lance l'installateur en mode silencieux dans le même dossier, et l'installateur rouvre Athena (/RELANCER=1).
Les données (config.toml, athena.db…) ne sont jamais touchées par l'installateur.
"""
import base64
import hashlib
import os
import re
import subprocess
import time
from urllib.parse import unquote

import db
import plateforme

REPO = "intoxzone/athena-assistant-vocal"
API_URL = f"https://api.github.com/repos/{REPO}/releases?per_page=15"
REPO_PAGE = f"https://github.com/{REPO}"
RELEASES_PAGE = f"{REPO_PAGE}/releases"
ISSUES_PAGE = f"{REPO_PAGE}/issues/new/choose"
DISCORD_PAGE = "https://discord.gg/mXRNDkwxaV"
_PAGE_PREFIX = f"{REPO_PAGE}/releases/"
_ASSET_PREFIX = f"{REPO_PAGE}/releases/download/"

NS, KEY = "maj", "etat"
CHECK_EVERY = 24 * 3600          # vérification automatique : au plus une fois par jour
RETRY_AFTER_ERROR = 3 * 3600     # après un échec (pas d'Internet…)
NOTES_MAX = 4000                 # caractères gardés du texte des nouveautés
TIMEOUT = 10
SETUP_MAX = 300 * 1024 * 1024    # un installateur plus gros est refusé (le vrai fait ~3 Mo)
WAIT_CLOSE_S = 120               # le PowerShell d'installation attend au plus 2 minutes la fermeture d'Athena
APP_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(APP_DIR)


class MajError(Exception):
    """Vérification impossible ; le message est fait pour être lu par l'utilisateur."""


def parse_version(text):
    """« v0.13.0 », « 0.12.1 bêta » → (0, 13, 0) ; None si ce n'est pas une version."""
    m = re.match(r"\s*v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?![\d.])", str(text or ""))
    return tuple(int(x) for x in m.groups()) if m else None


def version_text(v):
    return ".".join(str(x) for x in v)


_VERSION = None


def installed_version():
    """« 0.12.1 bêta » : lu une fois dans le badge du README (dossier du code, sinon dossier principal : forme du dépôt
    public), comme le diagnostic ; "" si introuvable. Le badge du README est la seule source de la version."""
    global _VERSION
    if _VERSION is None:
        _VERSION = ""
        here = os.path.dirname(os.path.abspath(__file__))
        for path in (os.path.join(here, "README.md"), os.path.join(os.path.dirname(here), "README.md")):
            try:
                with open(path, encoding="utf-8") as f:
                    m = re.search(r"badge/version-([0-9][0-9.]*(?:%20[^-/)\s]+)?)-", f.read())
            except OSError:
                continue
            if m:
                _VERSION = unquote(m.group(1)).strip()
                break
    return _VERSION


def is_git_install(app_dir=None):
    """Installation de développement (dossier Git) : la mise à jour se fait avec Git, pas par l'installateur."""
    app_dir = app_dir or APP_DIR
    return any(os.path.exists(os.path.join(d, ".git")) for d in (app_dir, os.path.dirname(app_dir)))


def install_kind(app_dir=None):
    """« git » (dossier de développement), « exe » (installée par Athena-Setup.exe : son désinstallateur unins000.exe est
    dans le dossier principal), « zip » (Installer.bat) ou « linux » (install.sh : pas d'installation automatique)."""
    app_dir = app_dir or APP_DIR
    if is_git_install(app_dir): return "git"
    if not plateforme.WINDOWS: return "linux"
    root = os.path.dirname(app_dir)
    try:
        if any(re.fullmatch(r"unins\d{3}\.exe", n, re.I) for n in os.listdir(root)): return "exe"
    except OSError:
        pass
    return "zip"


def _asset(release, name):
    for asset in release.get("assets") or []:
        if isinstance(asset, dict) and asset.get("name") == name:
            url = asset.get("browser_download_url")
            if isinstance(url, str) and url.startswith(_ASSET_PREFIX): return asset
    return None


def _setup_asset(release, version):
    """L'installateur Athena-Setup-<version>.exe attaché à la version (adresse vérifiée), ou None ; avec son empreinte
    (champ « digest » de GitHub) et l'adresse du fichier .sha256 attaché par la fabrication (secours)."""
    name = f"Athena-Setup-{version}.exe"
    asset = _asset(release, name)
    if asset is None: return None
    digest = asset.get("digest")
    sha = digest[7:].lower() if isinstance(digest, str) and re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest) else None
    size = asset.get("size")
    sha_file = _asset(release, name + ".sha256")
    return {"name": name, "url": asset["browser_download_url"], "sha256": sha,
            "sha_url": sha_file["browser_download_url"] if sha_file else None,
            "size": size if isinstance(size, int) and not isinstance(size, bool) and size > 0 else None}


def latest_release(releases):
    """La version la plus récente (par numéro, pas par date) parmi celles publiées ; None s'il n'y en a aucune."""
    best = None
    for rel in releases if isinstance(releases, list) else []:
        if not isinstance(rel, dict) or rel.get("draft"): continue
        v = parse_version(rel.get("tag_name"))
        if v and (best is None or v > best[0]): best = (v, rel)
    if best is None: return None
    v, rel = best
    url = rel.get("html_url")
    if not isinstance(url, str) or not url.startswith(_PAGE_PREFIX): url = RELEASES_PAGE      # jamais une adresse venue d'ailleurs
    body = rel.get("body") if isinstance(rel.get("body"), str) else ""
    name = rel.get("name") if isinstance(rel.get("name"), str) else ""
    published = rel.get("published_at") if isinstance(rel.get("published_at"), str) else ""
    return {"version": version_text(v), "name": name.strip()[:120], "url": url, "notes": body.strip()[:NOTES_MAX],
            "published": published[:10], "setup": _setup_asset(rel, version_text(v))}


def fetch_releases(http=None, timeout=TIMEOUT):
    if http is None:
        import requests as http
    try:
        r = http.get(API_URL, timeout=timeout, headers={"Accept": "application/vnd.github+json", "User-Agent": "Athena",
                                                         "X-GitHub-Api-Version": "2022-11-28"})
    except Exception as ex:
        raise MajError("GitHub ne répond pas (pas d'Internet ?).") from ex
    if r.status_code in (403, 429):
        raise MajError("GitHub limite les vérifications pour le moment : réessaie dans une heure.")
    if r.status_code != 200:
        raise MajError(f"Réponse inattendue de GitHub (code {r.status_code}).")
    try:
        data = r.json()
    except ValueError as ex:
        raise MajError("Réponse illisible de GitHub.") from ex
    if not isinstance(data, list):
        raise MajError("Réponse illisible de GitHub.")
    return data


# ------------------------------------------------------------------ état gardé dans athena.db
def _valid_setup(setup, version):
    if not (isinstance(setup, dict) and setup.get("name") == f"Athena-Setup-{version}.exe"
            and isinstance(setup.get("url"), str) and setup["url"].startswith(_ASSET_PREFIX)):
        return None
    sha = setup.get("sha256") if isinstance(setup.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", setup["sha256"]) else None
    sha_url = setup.get("sha_url") if isinstance(setup.get("sha_url"), str) and setup["sha_url"].startswith(_ASSET_PREFIX) else None
    size = setup.get("size") if isinstance(setup.get("size"), int) and not isinstance(setup.get("size"), bool) and setup["size"] > 0 else None
    return {"name": setup["name"], "url": setup["url"], "sha256": sha, "sha_url": sha_url, "size": size}


def _valid_latest(lat):
    if not isinstance(lat, dict) or not parse_version(lat.get("version")): return None
    url = lat.get("url") if isinstance(lat.get("url"), str) and lat["url"].startswith(_PAGE_PREFIX) else RELEASES_PAGE
    setup = _valid_setup(lat.get("setup"), lat["version"])
    out = {"version": lat["version"], "url": url, "setup": setup}
    for k in ("name", "notes", "published"):
        out[k] = lat[k] if isinstance(lat.get(k), str) else ""
    return out


def saved_state():
    """Dernier résultat gardé : {"checked": horodatage, "error": "", "latest": {…} ou None}."""
    try:
        st = db.get(NS, KEY)
    except db.Error:
        st = None
    if not isinstance(st, dict): return {"checked": 0, "error": "", "latest": None}
    checked = st.get("checked")
    return {"checked": checked if isinstance(checked, (int, float)) and not isinstance(checked, bool) else 0,
            "error": st.get("error") if isinstance(st.get("error"), str) else "",
            "latest": _valid_latest(st.get("latest"))}


def _save(st):
    try:
        db.put(NS, KEY, st)
    except db.Error as ex:
        print(f"[MàJ] résultat non gardé ({type(ex).__name__}).")


def due(now=None, st=None):
    """Faut-il revérifier automatiquement ? (une fois par jour ; 3 heures après un échec)"""
    now = time.time() if now is None else now
    st = saved_state() if st is None else st
    wait = RETRY_AFTER_ERROR if st["error"] else CHECK_EVERY
    return not st["checked"] or now - st["checked"] >= wait or st["checked"] > now + 60      # horloge revenue en arrière


def describe(current, st):
    """Ce que l'interface affiche : {"current", "checked", "error", "latest", "available"}."""
    cur, lat = parse_version(current), st.get("latest")
    available = bool(cur and lat and parse_version(lat.get("version")) and parse_version(lat["version"]) > cur)
    return {"current": version_text(cur) if cur else "", "checked": st.get("checked") or 0, "error": st.get("error") or "",
            "latest": lat, "available": available}


def check(current, http=None, now=None):
    """Interroge GitHub, garde le résultat et le décrit. Ne lève jamais d'exception : l'erreur est dans « error »."""
    now = time.time() if now is None else now
    try:
        st = {"checked": now, "error": "", "latest": _valid_latest(latest_release(fetch_releases(http)))}
    except MajError as ex:
        old = saved_state()
        st = {"checked": now, "error": str(ex), "latest": old["latest"]}     # on garde ce qu'on savait déjà
    _save(st)
    res = describe(current, st)
    if res["error"]: print(f"[MàJ] vérification impossible : {res['error']}")
    elif res["available"]: print(f"[MàJ] Athena {res['latest']['version']} est disponible (installée : {res['current'] or '?'}).")
    else: print(f"[MàJ] Athena est à jour ({res['current'] or '?'}).")
    return res


def clean_notes(text, limit=1500):
    """Texte des nouveautés pour l'écran : sans les marques Markdown les plus courantes, coupé proprement."""
    lines = []
    for line in str(text or "").replace("\r", "").split("\n"):
        line = re.sub(r"^\s{0,3}#{1,6}\s*", "", line)                 # titres
        line = re.sub(r"^\s*[-*+]\s+", "• ", line)                    # puces
        line = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), line)    # gras
        line = re.sub(r"`([^`]*)`", r"\1", line)
        line = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", line)        # liens et images : seulement leur texte
        lines.append(line.rstrip())
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    if len(out) > limit:
        cut = out.rfind("\n", 0, limit)
        out = out[:cut if cut > limit // 2 else limit].rstrip() + "\n…"
    return out


# ------------------------------------------------------------------ téléchargement et installation
def download_dir():
    """%LOCALAPPDATA%\\Temp\\Athena-maj (pas %TEMP% : chemin abrégé « NOM~1 » sur une session avec accent)."""
    return os.path.join(plateforme.temp_root(), "Athena-maj")


def clean_downloads(current, dest_dir=None):
    """Au lancement : efface les installateurs téléchargés d'une version déjà installée (ou plus ancienne) et les restes
    d'un téléchargement interrompu. Renvoie le nombre de fichiers effacés."""
    cur, dest_dir, n = parse_version(current), dest_dir or download_dir(), 0
    try:
        names = os.listdir(dest_dir)
    except OSError:
        return 0
    for name in names:
        m = re.fullmatch(r"Athena-Setup-(\d+\.\d+\.\d+)\.exe(\.part)?|installation-maj\.log", name)
        if not m: continue
        v = parse_version(m.group(1)) if m.group(1) else None
        if m.group(2) or (v and cur and v <= cur) or (not m.group(1) and cur):
            try: os.remove(os.path.join(dest_dir, name)); n += 1
            except OSError: pass
    return n


def expected_sha256(setup, http=None, timeout=TIMEOUT):
    """L'empreinte annoncée par GitHub (« digest »), sinon celle du fichier .sha256 attaché ; MajError si aucune."""
    if setup.get("sha256"): return setup["sha256"]
    if setup.get("sha_url"):
        if http is None:
            import requests as http
        try:
            r = http.get(setup["sha_url"], timeout=timeout, headers={"User-Agent": "Athena"})
        except Exception as ex:
            raise MajError("GitHub ne répond pas (pas d'Internet ?).") from ex
        if r.status_code == 200:
            m = re.match(r"\s*([0-9a-fA-F]{64})\b", r.text[:300] if isinstance(r.text, str) else "")
            if m: return m.group(1).lower()
    raise MajError("Empreinte de l'installateur introuvable : impossible de vérifier qu'il est intact, rien n'est installé.")


def download_setup(setup, dest_dir=None, progress=None, cancel=None, http=None, timeout=30):
    """Télécharge l'installateur, vérifie son empreinte et renvoie son chemin. progress(reçu, total) ; cancel = threading.Event.
    Rien n'est gardé si le téléchargement échoue, est annulé, est trop gros ou ne correspond pas à l'empreinte."""
    if not isinstance(setup, dict) or not str(setup.get("url", "")).startswith(_ASSET_PREFIX) \
            or not re.fullmatch(r"Athena-Setup-\d+\.\d+\.\d+\.exe", str(setup.get("name", ""))):
        raise MajError("Installateur introuvable pour cette version.")
    if http is None:
        import requests as http
    want = expected_sha256(setup, http=http)
    dest_dir = dest_dir or download_dir()
    os.makedirs(dest_dir, exist_ok=True)
    path = os.path.join(dest_dir, setup["name"]); part = path + ".part"
    total = setup.get("size") or 0
    h, got = hashlib.sha256(), 0
    try:
        try:
            r = http.get(setup["url"], stream=True, timeout=timeout, headers={"User-Agent": "Athena"})
        except Exception as ex:
            raise MajError("GitHub ne répond pas (pas d'Internet ?).") from ex
        if r.status_code != 200:
            raise MajError(f"Téléchargement refusé par GitHub (code {r.status_code}).")
        try:
            total = int(r.headers.get("Content-Length") or total or 0)
        except (TypeError, ValueError):
            pass
        if total > SETUP_MAX: raise MajError("Installateur anormalement gros : rien n'est installé.")
        first = b""
        with open(part, "wb") as f:
            try:
                for chunk in r.iter_content(256 * 1024):
                    if cancel is not None and cancel.is_set(): raise MajError("Téléchargement annulé.")
                    if not chunk: continue
                    if not first: first = chunk[:2]
                    got += len(chunk)
                    if got > SETUP_MAX: raise MajError("Installateur anormalement gros : rien n'est installé.")
                    h.update(chunk); f.write(chunk)
                    if progress: progress(got, total)
            except MajError:
                raise
            except Exception as ex:
                raise MajError("Téléchargement interrompu : réessaie.") from ex
        if h.hexdigest() != want:
            raise MajError("L'installateur téléchargé ne correspond pas à l'empreinte annoncée par GitHub : rien n'est installé.")
        if first != b"MZ":
            raise MajError("Le fichier téléchargé n'est pas un programme Windows : rien n'est installé.")
        os.replace(part, path)
        return path
    finally:
        if os.path.exists(part):
            try: os.remove(part)
            except OSError: pass


def _ps_quote(text):
    return "'" + str(text).replace("'", "''") + "'"


def install_script(setup_path, root, pid, log_path):
    """Script PowerShell : attend la fin du processus d'Athena (pid), puis lance l'installateur en silencieux dans le
    même dossier ; l'installateur rouvre Athena à la fin (/RELANCER=1)."""
    args = ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELANCER=1", f'/DIR="{root}"', f'/LOG="{log_path}"']
    return ("$ErrorActionPreference = 'SilentlyContinue'\n"
            f"Wait-Process -Id {int(pid)} -Timeout {WAIT_CLOSE_S}\n"
            "Start-Sleep -Milliseconds 500\n"
            f"Start-Process -FilePath {_ps_quote(setup_path)} -ArgumentList @({', '.join(_ps_quote(a) for a in args)})\n")


def launch_installer(setup_path, root=None, pid=None, popen=None):
    """Lance (sans fenêtre) le PowerShell qui installera la mise à jour après la fermeture d'Athena."""
    root = root or ROOT_DIR
    pid = os.getpid() if pid is None else pid
    log_path = os.path.join(os.path.dirname(setup_path), "installation-maj.log")
    script = install_script(setup_path, root, pid, log_path)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")       # aucun souci de guillemets ni d'accents
    windir = os.environ.get("SystemRoot") or r"C:\Windows"
    ps = os.path.join(windir, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    (popen or subprocess.Popen)([ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                                 "-EncodedCommand", encoded], creationflags=flags, close_fds=True)
    print("[MàJ] installateur vérifié : installation après la fermeture d'Athena.")
