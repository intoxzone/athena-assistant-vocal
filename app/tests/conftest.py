"""Réglages communs à tous les tests d'Athena.

Les tests ne touchent JAMAIS à ton installation :
- ils lisent une configuration vide (valeurs par défaut du code), pas ton config.toml ;
- ils n'ont pas accès au réseau (ni Internet, ni Ollama, ni ton SearXNG) : un test qui essaierait échouerait ;
- tes clés et mots de passe sont invisibles (variables ATHENA_* retirées, registre Windows jamais lu) ;
- tes fichiers personnels (rappels, routines, historique, compteurs…) sont remplacés par des fichiers temporaires.
"""
import os
import socket
import sys
import tempfile

import pytest

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)

# Avant d'importer le moteur : une configuration qui n'existe pas = valeurs par défaut du code.
os.environ["ATHENA_CONFIG"] = os.path.join(tempfile.gettempdir(), "athena-tests-pas-de-config.toml")


class ReseauInterdit(RuntimeError):
    pass


def _pas_de_reseau(*args, **kwargs):
    raise ReseauInterdit("les tests n'ont pas le droit d'utiliser le réseau")


@pytest.fixture(scope="session", autouse=True)
def sans_reseau():
    mp = pytest.MonkeyPatch()
    mp.setattr(socket.socket, "connect", _pas_de_reseau)
    mp.setattr(socket.socket, "connect_ex", _pas_de_reseau)
    mp.setattr(socket, "create_connection", _pas_de_reseau)
    yield
    mp.undo()


@pytest.fixture(autouse=True)
def isole(tmp_path, monkeypatch):
    """Chaque test a ses propres fichiers vides et ne voit aucun secret."""
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        import engine, routines, reminders, history, usage, veille, agenda, config, recherche, emploi, db, cles
    for nom in [k for k in os.environ if k.startswith("ATHENA_") and k != "ATHENA_CONFIG"]:
        monkeypatch.delenv(nom)
    lire = lambda name, default=None: os.environ.get(name) or default      # jamais le registre Windows (tes vraies clés)
    monkeypatch.setattr(config, "get_secret", lire)                       # utilisé par recherche.py
    monkeypatch.setattr(engine, "get_secret", lire)
    monkeypatch.setattr(cles, "windows_value", lambda name: os.environ.get(name) or None)   # coffre des clés : jamais le registre
    monkeypatch.setattr(cles, "remove_windows", lambda name: bool(os.environ.pop(name, None)))   # ni l'effacement d'une vraie variable
    cles.clear_cache()
    monkeypatch.setattr(engine, "ensure_ollama", lambda *a, **k: False)
    monkeypatch.setattr(engine, "PREFS_PATH", str(tmp_path / "prefs.json"))
    monkeypatch.setattr(recherche, "_usage", None)                        # compteur Brave : recréé dans le dossier temporaire
    # état de la recherche remis à neuf (pauses, crédits, chiffre officiel de Brave, avertissements de l'interface)
    monkeypatch.setattr(recherche, "_tavily", {"off_until": 0.0, "used": None, "limit": None, "checked": 0.0, "error": ""})
    monkeypatch.setattr(recherche, "_brave", {"off_until": 0.0, "error": ""})
    monkeypatch.setattr(recherche, "_official", {"used": None, "month": None})
    monkeypatch.setattr(recherche, "_TAVILY_NOTIFY", None)
    monkeypatch.setattr(recherche, "_USAGE_NOTIFY", None)
    monkeypatch.setattr(emploi, "_jooble_pause", {"until": 0.0, "why": ""})   # Jooble : aucune pause héritée d'un autre test
    monkeypatch.setattr(routines, "PATH", str(tmp_path / "routines.json"))
    monkeypatch.setattr(reminders, "REMINDERS_PATH", str(tmp_path / "reminders.json"))
    monkeypatch.setattr(history, "HISTORY_PATH", str(tmp_path / "history.json"))
    monkeypatch.setattr(usage, "USAGE_PATH", str(tmp_path / "usage.json"))
    monkeypatch.setattr(veille, "SEEN_PATH", str(tmp_path / "veille_vue.json"))
    monkeypatch.setattr(agenda, "TOKEN_PATH", str(tmp_path / "agenda_token.json"))
    db.close()
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "athena.db"))      # base de données : jamais la tienne
    yield
    db.close()                                                            # libère le fichier (Windows) avant d'effacer le dossier


@pytest.fixture(scope="session")
def engine():
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        import engine as module
    assert module.CONFIG_PATH == os.environ["ATHENA_CONFIG"], "les tests ne doivent pas lire ton config.toml"
    return module
