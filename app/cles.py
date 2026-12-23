"""Coffre des clés d'Athena : clés d'API (Tavily, Brave, Jooble), mots de passe (SearXNG, boîtes mail) et accès à l'agenda Google.

- Rangés dans athena.db (table `secrets`), chiffrés par le coffre de Windows (coffre.py) : seul ton compte Windows,
  sur ce PC, peut les relire. Une copie du fichier ailleurs ne montre que des octets illisibles.
- Chaque clé porte le nom de la variable d'environnement qu'elle remplace (ATHENA_TAVILY_KEY...). Une clé créée avant avec
  `setx` (ou Configurer.bat) continue de marcher : `get` la cherche dans Athena d'abord, puis dans les variables de Windows.
- Rien n'est jamais affiché en entier ni écrit dans le journal : `masked` ne montre que les 4 derniers caractères.
"""
import os
import threading
import time

import coffre
import db

_lock = threading.RLock()
_cache = {}                       # nom → valeur déchiffrée (vidé à chaque écriture ou suppression)
_warned = set()                   # noms déjà signalés illisibles (une seule ligne de journal par clé)
_MISSING = object()


def _db_path():
    return db.DB_PATH


def read(name):
    """Valeur gardée dans Athena (déchiffrée), ou None. Une clé chiffrée sur un autre PC ou une autre session : None (signalé une fois)."""
    with _lock:
        key = (_db_path(), name)
        hit = _cache.get(key, _MISSING)
        if hit is not _MISSING: return hit
        try:
            with db._lock:
                row = db.connection().execute("SELECT value FROM secrets WHERE name = ?", (name,)).fetchone()
        except db.Error:
            return None                                   # base illisible : on ne garde rien en cache, on réessaiera
        value = None
        if row:
            try:
                value = coffre.unprotect(bytes(row[0])).decode("utf-8")
            except (coffre.CoffreError, UnicodeDecodeError):
                if name not in _warned:
                    _warned.add(name)
                    print(f"[Clés] {name} illisible (chiffrée sur un autre PC ou une autre session Windows) : à saisir de nouveau dans les réglages.")
        _cache[key] = value
        return value


def write(name, value):
    """Garde `value` chiffrée. Lève coffre.CoffreError (coffre de Windows indisponible) ou db.Error : rien n'est alors écrit en clair."""
    value = str(value or "").strip()
    if not value: raise ValueError("valeur vide")
    blob = coffre.protect(value.encode("utf-8"))
    with _lock:
        with db.transaction() as c:
            c.execute("INSERT OR REPLACE INTO secrets(name, value, updated) VALUES (?, ?, ?)", (name, blob, time.time()))
        _cache.pop((_db_path(), name), None)
        _warned.discard(name)


def delete(name):
    """Retire la clé d'Athena (la variable de Windows, s'il y en a une, n'est pas touchée : voir remove_windows)."""
    with _lock:
        with db.transaction() as c:
            c.execute("DELETE FROM secrets WHERE name = ?", (name,))
        _cache.pop((_db_path(), name), None)
        _warned.discard(name)


def stored(name):
    """True si Athena garde une valeur pour ce nom (même illisible)."""
    try:
        with db._lock:
            return db.connection().execute("SELECT 1 FROM secrets WHERE name = ?", (name,)).fetchone() is not None
    except db.Error:
        return False


def names():
    try:
        with db._lock:
            return [r[0] for r in db.connection().execute("SELECT name FROM secrets ORDER BY name")]
    except db.Error:
        return []


# ------------------------------------------------------------------ variables de Windows (setx, Configurer.bat)
def windows_value(name):
    """Variable d'environnement du processus, sinon relue dans le registre de Windows (HKCU\\Environment, là où `setx` l'écrit)."""
    value = os.environ.get(name)
    if value: return value
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, kind = winreg.QueryValueEx(key, name)
        if kind == winreg.REG_EXPAND_SZ: value = os.path.expandvars(value)
        return value if isinstance(value, str) and value else None
    except (ImportError, OSError):
        return None


def remove_windows(name):
    """Supprime la variable de Windows (comme si elle n'avait jamais été créée avec setx). Retourne True si elle existait."""
    existed = bool(os.environ.pop(name, None))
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


# ------------------------------------------------------------------ ce qu'utilise le reste d'Athena
def get(name, default=None):
    """La clé gardée dans Athena, sinon la variable de Windows, sinon `default`."""
    return read(name) or windows_value(name) or default


def source(name):
    """« athena » (gardée chiffrée dans Athena), « windows » (variable créée avec setx), « illisible » ou None (aucune)."""
    if read(name): return "athena"
    if windows_value(name): return "windows"
    if stored(name): return "illisible"
    return None


def masked(value):
    """« ●●●● 8f2a » : jamais la clé entière. Une valeur courte n'est pas du tout montrée."""
    value = str(value or "")
    if not value: return ""
    return "●●●● " + value[-4:] if len(value) >= 12 else "●●●●"


def clear_cache():
    with _lock:
        _cache.clear()
