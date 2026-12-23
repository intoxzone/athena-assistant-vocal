"""Routine du matin = routine d'exemple de routines.json (plus rien en dur dans le code ni dans config.toml, 23/12/2026)."""
import json
import os

import db
import routines


def test_premiere_ouverture_cree_l_exemple(engine):
    assert not os.path.exists(routines.PATH) and db.get(routines.NS, routines.KEY) is None
    items, _ = engine.routines_for_editor()
    assert [r["nom"] for r in items] == ["Routine du matin"]
    data = db.get(routines.NS, routines.KEY)                               # écrite dans la base : une routine comme les autres
    assert not os.path.exists(routines.PATH)                               # plus de routines.json
    assert [p["type"] for p in data[0]["parties"]] == ["meteo", "agenda", "mails", "emploi", "actu", "actu"]
    assert [p["titre"] for p in data[0]["parties"] if p["type"] == "actu"] == ["Actualité politique en France", "Actualité dans le monde"]
    assert routines.check(routines.example_routines())[1] == []           # l'exemple respecte les règles de l'éditeur
    assert engine.is_routine_request("Athena, lance ma routine du matin")["nom"] == "Routine du matin"
    assert engine.is_routine_request("routine matinale")
    assert engine.is_routine_request("lance la routine") is None          # phrase ambiguë retirée


def test_exemple_modifie_ou_supprime_reste_ainsi(engine):
    engine.routines_for_editor()
    items, _ = engine.routines_for_editor()
    items[0]["nom"] = "Mon matin"
    assert engine.save_routines(items) == []
    assert engine.routines_for_editor()[0][0]["nom"] == "Mon matin"
    assert engine.save_routines([]) == []
    assert engine.routines_for_editor()[0] == []                          # toutes supprimées : l'exemple ne revient pas
    assert engine.is_routine_request("routine du matin") is None


def test_fichier_abime_pas_remplace_par_l_exemple(engine):
    with open(routines.PATH, "w", encoding="utf-8") as f: f.write("{pas du json")
    assert engine.routines_for_editor()[0] == []
    assert os.path.exists(routines.PATH + ".bad")                         # le fichier de l'utilisateur est gardé de côté
    assert db.get(routines.NS, routines.KEY) is None                      # et pas remplacé par l'exemple
    routines._cache.update(db=None, data=None)
    assert engine.routines_for_editor()[0] == [] and db.get(routines.NS, routines.KEY) is None   # ni au lancement suivant


def test_ancien_fichier_importe_une_fois(engine):
    ancien = {"version": 1, "routines": routines.example_routines()}
    ancien["routines"][0]["nom"] = "Mon matin à moi"
    with open(routines.PATH, "w", encoding="utf-8") as f: json.dump(ancien, f, ensure_ascii=False)
    items, _ = engine.routines_for_editor()
    assert [r["nom"] for r in items] == ["Mon matin à moi"]               # ses routines, pas l'exemple
    assert not os.path.exists(routines.PATH) and os.path.exists(routines.PATH + ".migre")
    assert engine.save_routines([]) == []
    with open(routines.PATH, "w", encoding="utf-8") as f: json.dump(ancien, f)   # un vieux fichier qui réapparaît n'est plus importé
    routines._cache.update(db=None, data=None)
    assert engine.routines_for_editor()[0] == []


def test_base_illisible_rien_remplace(engine, monkeypatch):
    vrai_get = db.get
    def boom(*a, **k): raise db.Error("disque plein")
    monkeypatch.setattr(db, "get", boom)
    assert routines.load() == []                                          # pas None : l'exemple n'écrase rien
    monkeypatch.setattr(db, "get", vrai_get)                              # JAMAIS monkeypatch.undo() : il défait aussi conftest (vraie base)
    assert db.get(routines.NS, routines.KEY) is None
