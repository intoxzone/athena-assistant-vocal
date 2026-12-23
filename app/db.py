"""Base de données locale d'Athena : un seul fichier, athena.db (SQLite, inclus dans Python : rien à installer).

Elle remplace peu à peu les fichiers JSON personnels (prefs.json, usage.json, veille_vue.json, puis rappels, routines,
historique...). Chaque partie d'Athena garde ses fonctions habituelles : seul l'endroit où elle lit et écrit change.

- Fichier à côté du code, ignoré par Git (données personnelles). Mode WAL : écritures sûres même si plusieurs fils
  écrivent en même temps, et une coupure de courant n'abîme pas la base.
- Base abîmée : mise de côté (athena.db.bad-AAAAMMJJ-HHMMSS) et une base neuve est créée ; Athena ne plante pas.
- Migration : au premier usage d'un type de données, l'ancien fichier JSON est copié dans la base, puis renommé
  en « .json.migre » (gardé comme sauvegarde, jamais supprimé). Un JSON abîmé est renommé en « .bad ».
- Données « clé → valeur » (préférences, compteurs...) : table `kv`, une ligne par clé, valeur en JSON.
"""
import atexit
import contextlib
import json
import os
import sqlite3
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("ATHENA_DB") or os.path.join(HERE, "athena.db")     # ATHENA_DB : autre base (essais hors des tests)
SCHEMA_VERSION = 4                 # 1 : meta + kv ; 2 : rappels ; 3 : historique des discussions ; 4 : clés et mots de passe (chiffrés)
Error = sqlite3.Error

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kv (
    ns    TEXT NOT NULL,            -- espace : prefs, usage, veille_vue...
    key   TEXT NOT NULL,
    value TEXT NOT NULL,            -- valeur en JSON
    PRIMARY KEY (ns, key)
);
CREATE TABLE IF NOT EXISTS reminders (       -- rappels, minuteurs, réveils (reminders.py)
    id      TEXT PRIMARY KEY,
    kind    TEXT NOT NULL,                   -- minuteur, rappel, reveil
    due     REAL NOT NULL,                   -- heure de sonnerie (secondes depuis 1970)
    text    TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS conversations (   -- discussions de la barre de gauche (history.py)
    id        TEXT PRIMARY KEY,
    title     TEXT NOT NULL,                 -- vide si la discussion commence par un échange privé (titre chiffré dans title_enc)
    title_enc BLOB,                          -- titre chiffré par le coffre de Windows (coffre.py), sinon NULL
    created   REAL NOT NULL,
    updated   REAL NOT NULL,
    pinned    INTEGER NOT NULL DEFAULT 0,
    tokens    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS turns (           -- échanges d'une discussion, dans l'ordre
    conv  TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    pos   INTEGER NOT NULL,
    enc   INTEGER NOT NULL DEFAULT 0,        -- 1 : `data` est chiffré par le coffre de Windows (échange privé gardé en entier)
    data  BLOB NOT NULL,                     -- l'échange en JSON (question, réponse, sources, données d'affichage)
    PRIMARY KEY (conv, pos)
);
CREATE TABLE IF NOT EXISTS secrets (         -- clés d'API, mots de passe, accès à l'agenda (cles.py)
    name    TEXT PRIMARY KEY,                -- nom de la variable qu'elle remplace (ATHENA_TAVILY_KEY...)
    value   BLOB NOT NULL,                   -- valeur chiffrée par le coffre de Windows : jamais en clair dans ce fichier
    updated REAL NOT NULL
);
"""

_lock = threading.RLock()
_conn = None
_conn_path = None


def _open(path):
    c = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)   # isolation_level=None : BEGIN à la main
    try:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.execute("PRAGMA foreign_keys=ON")
        c.executescript(_SCHEMA)
        c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('schema', ?)", (str(SCHEMA_VERSION),))   # tables créées si absentes
        if c.execute("PRAGMA quick_check").fetchone()[0] != "ok": raise sqlite3.DatabaseError("vérification échouée")
    except BaseException:
        c.close()                    # sinon le fichier reste ouvert et Windows refuse de le renommer
        raise
    return c


def _set_aside(path):
    """Base illisible : elle et ses fichiers de journal sont renommés (jamais supprimés)."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(path + suffix):
            try: os.replace(path + suffix, f"{path}.bad-{stamp}{suffix}")
            except OSError: pass


def connection():
    """La connexion partagée (ouverte au premier appel, rouverte si DB_PATH a changé, par exemple dans les tests)."""
    global _conn, _conn_path
    with _lock:
        if _conn is not None and _conn_path == DB_PATH: return _conn
        close()
        try:
            c = _open(DB_PATH)
        except sqlite3.OperationalError:
            raise                    # base verrouillée, disque plein, dossier interdit : on ne touche pas au fichier
        except sqlite3.DatabaseError as e:
            print(f"[Base] {os.path.basename(DB_PATH)} illisible ({type(e).__name__}) : mise de côté, base neuve créée.")
            _set_aside(DB_PATH)
            c = _open(DB_PATH)
        _conn, _conn_path = c, DB_PATH
        return c


def close():
    """Ferme la connexion (fin d'Athena, tests)."""
    global _conn, _conn_path
    with _lock:
        if _conn is not None:
            try: _conn.close()
            except Exception: pass
        _conn, _conn_path = None, None


atexit.register(close)              # fin d'Athena : la base est refermée proprement (le journal WAL est reversé dans athena.db)


@contextlib.contextmanager
def transaction():
    """Bloc d'écritures « tout ou rien »."""
    with _lock:
        c = connection()
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
        except BaseException:
            c.execute("ROLLBACK")
            raise
        c.execute("COMMIT")


# ------------------------------------------------------------------ données « clé → valeur »
def get_ns(ns):
    """Toutes les clés d'un espace : {clé: valeur}. Une valeur illisible est ignorée."""
    with _lock:
        rows = connection().execute("SELECT key, value FROM kv WHERE ns = ?", (ns,)).fetchall()
    out = {}
    for key, value in rows:
        try: out[key] = json.loads(value)
        except ValueError: pass
    return out


def get(ns, key, default=None):
    with _lock:
        row = connection().execute("SELECT value FROM kv WHERE ns = ? AND key = ?", (ns, key)).fetchone()
    if row is None: return default
    try: return json.loads(row[0])
    except ValueError: return default


def put(ns, key, value):
    data = json.dumps(value, ensure_ascii=False)            # avant la transaction : une valeur impossible n'écrit rien
    with transaction() as c:
        c.execute("INSERT INTO kv(ns, key, value) VALUES (?, ?, ?) ON CONFLICT(ns, key) DO UPDATE SET value = excluded.value",
                  (ns, str(key), data))


def replace_ns(ns, values):
    """Remplace tout un espace par le dictionnaire donné (les clés absentes sont retirées)."""
    if not isinstance(values, dict): raise TypeError("un dictionnaire est attendu")
    rows = [(ns, str(k), json.dumps(v, ensure_ascii=False)) for k, v in values.items()]
    with transaction() as c:
        c.execute("DELETE FROM kv WHERE ns = ?", (ns,))
        c.executemany("INSERT INTO kv(ns, key, value) VALUES (?, ?, ?)", rows)


# ------------------------------------------------------------------ migration des anciens fichiers JSON
def _meta(key):
    with _lock:
        row = connection().execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def migrate_json(ns, json_path, convert, store):
    """Une seule fois par type de données : si l'ancien fichier JSON existe, `convert(données lues)` puis `store(résultat)`
    dans la base, et le fichier devient « .json.migre ». Rien n'est fait si c'est déjà fait. Retourne True si des données
    ont été importées. `store` écrit dans la base (il est appelé hors de toute transaction)."""
    flag = "migre:" + ns
    with _lock:
        if _meta(flag): return False
        imported = False
        if json_path and os.path.isfile(json_path):
            try:
                with open(json_path, encoding="utf-8") as f:
                    data = convert(json.load(f))
            except (OSError, ValueError, TypeError, AttributeError) as e:
                print(f"[Base] {os.path.basename(json_path)} illisible ({type(e).__name__}) : mis de côté (.bad), rien d'importé.")
                try: os.replace(json_path, json_path + ".bad")
                except OSError: pass
            else:
                store(data)
                imported = True
                try: os.replace(json_path, json_path + ".migre")
                except OSError: pass
                print(f"[Base] {os.path.basename(json_path)} importé dans {os.path.basename(DB_PATH)} (ancien fichier gardé en .migre).")
        with transaction() as c:
            c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (flag, time.strftime("%Y-%m-%d %H:%M:%S")))
        return imported


def migrate_kv(ns, json_path, convert=None):
    """Migration d'un JSON « dictionnaire » vers l'espace `ns` de la table kv."""
    def conv(d):
        d = convert(d) if convert else d
        if not isinstance(d, dict): raise TypeError("forme inattendue")
        return d
    return migrate_json(ns, json_path, conv, lambda d: replace_ns(ns, d))
