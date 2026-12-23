"""Compteur de tokens par discussion (history.py)."""
import json

import db
import history


def test_tokens_par_discussion(tmp_path):
    path = str(tmp_path / "h.json")
    s = history.HistoryStore(path)
    a = s.add_turn(None, "q1", "r1", tokens=100)
    assert s.tokens(a) == 100
    s.add_turn(a, "q2", "r2", tokens=50)
    assert s.add_tokens(a, 30) and s.tokens(a) == 180
    b = s.add_turn(None, "autre", "r", tokens=7)
    assert s.tokens(b) == 7 and s.tokens(None) == 0
    assert s.add_tokens("inconnue", 5) is False
    s.add_tokens(a, -4); s.add_tokens(a, True)          # valeurs abîmées ignorées
    assert s.tokens(a) == 180
    relu = history.HistoryStore(path)
    assert relu.tokens(a) == 180 and relu.tokens(b) == 7


def test_ancien_fichier_sans_compteur(tmp_path):
    path = tmp_path / "h.json"                       # ancien history.json, d'avant le compteur de tokens
    path.write_text(json.dumps({"version": 1, "conversations": [
        {"id": "abc", "title": "q", "created": 1.0, "updated": 9e12, "pinned": False, "turns": [{"q": "q", "a": "r", "sources": []}]}]}),
        encoding="utf-8")
    s = history.HistoryStore(str(path))
    assert s.tokens("abc") == 0 and not path.exists()             # importé dans la base, ancien fichier renommé en .migre
    with db.transaction() as c: c.execute("UPDATE conversations SET tokens = 'beaucoup'")
    assert history.HistoryStore(str(path)).tokens("abc") == 0     # valeur abîmée : 0
