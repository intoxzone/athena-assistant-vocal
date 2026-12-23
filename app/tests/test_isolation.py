"""Vérifie que les tests sont bien isolés de ton installation (réseau, clés, configuration, fichiers personnels)."""
import os

import pytest
import requests

import conftest


def test_pas_de_reseau():
    with pytest.raises((conftest.ReseauInterdit, requests.exceptions.ConnectionError)):
        requests.get("https://example.com", timeout=2)


def test_pas_de_cle(engine, monkeypatch):
    assert not engine.get_secret("ATHENA_BRAVE_KEY")
    assert not engine.get_secret("ATHENA_TAVILY_KEY")
    assert engine.search_mode() == ""                       # aucune recherche possible sans clé


def test_configuration_par_defaut(engine):
    assert not os.path.exists(engine.CONFIG_PATH)
    assert engine.SEARX_URL == ""                           # rien de ta configuration
    assert engine.MODEL_NAME == "qwen3.5:9b"


def test_fichiers_temporaires(engine, tmp_path):
    import reminders, routines, history, usage, db
    for chemin in (engine.PREFS_PATH, routines.PATH, reminders.REMINDERS_PATH, history.HISTORY_PATH, usage.USAGE_PATH, db.DB_PATH):
        assert str(chemin).startswith(str(tmp_path)), chemin
