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
        import engine, routines, reminders, history, usage, veille, agenda
    for nom in [k for k in os.environ if k.startswith("ATHENA_") and k != "ATHENA_CONFIG"]:
        monkeypatch.delenv(nom)
    monkeypatch.setattr(engine, "get_secret", lambda name, default=None: os.environ.get(name) or default)
    monkeypatch.setattr(engine, "ensure_ollama", lambda *a, **k: False)
    monkeypatch.setattr(engine, "PREFS_PATH", str(tmp_path / "prefs.json"))
    monkeypatch.setattr(engine, "_usage", None)
    monkeypatch.setattr(routines, "PATH", str(tmp_path / "routines.json"))
    monkeypatch.setattr(reminders, "REMINDERS_PATH", str(tmp_path / "reminders.json"))
    monkeypatch.setattr(history, "HISTORY_PATH", str(tmp_path / "history.json"))
    monkeypatch.setattr(usage, "USAGE_PATH", str(tmp_path / "usage.json"))
    monkeypatch.setattr(veille, "SEEN_PATH", str(tmp_path / "veille_vue.json"))
    monkeypatch.setattr(agenda, "TOKEN_PATH", str(tmp_path / "agenda_token.json"))
    yield


@pytest.fixture(scope="session")
def engine():
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        import engine as module
    assert module.CONFIG_PATH == os.environ["ATHENA_CONFIG"], "les tests ne doivent pas lire ton config.toml"
    return module
