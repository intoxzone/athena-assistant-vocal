"""Base de données athena.db (db.py) : clé → valeur, migration des anciens JSON, base abîmée, écritures simultanées.
Tout se passe dans le dossier temporaire du test (conftest.py redirige db.DB_PATH)."""
import json
import os
import threading

import db


def _ecrire(chemin, donnees):
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(donnees if isinstance(donnees, str) else json.dumps(donnees))


def test_cle_valeur():
    db.put("essai", "a", {"x": 1, "texte": "été « ok »"})
    assert db.get("essai", "a") == {"x": 1, "texte": "été « ok »"} and db.get("essai", "b", 5) == 5
    db.replace_ns("essai", {"b": [1, 2], "c": None})
    assert db.get_ns("essai") == {"b": [1, 2], "c": None}                 # « a » retiré
    assert db.get_ns("autre") == {}


def test_valeur_impossible_n_ecrit_rien():
    db.replace_ns("essai", {"a": 1})
    try:
        db.replace_ns("essai", {"a": 2, "b": object()})
    except TypeError:
        pass
    assert db.get_ns("essai") == {"a": 1}


def test_migration_des_preferences(engine):
    _ecrire(engine.PREFS_PATH, {"audio": {"input": "Micro"}, "ui": {"sidebar": False}})
    assert engine.load_prefs() == {"audio": {"input": "Micro"}, "ui": {"sidebar": False}}
    assert not os.path.exists(engine.PREFS_PATH) and os.path.exists(engine.PREFS_PATH + ".migre")   # sauvegarde gardée
    _ecrire(engine.PREFS_PATH, {"ui": {"sidebar": True}})                  # un vieux fichier qui réapparaît : plus jamais importé
    assert engine.load_prefs()["ui"] == {"sidebar": False}
    assert engine.save_prefs({"ui": {"tokens": False}}) and engine.load_prefs() == {"ui": {"tokens": False}}


def test_json_abime_mis_de_cote(engine):
    _ecrire(engine.PREFS_PATH, "{pas du json")
    assert engine.load_prefs() == {}
    assert os.path.exists(engine.PREFS_PATH + ".bad") and not os.path.exists(engine.PREFS_PATH + ".migre")


def test_sauvegarde_avant_lecture_importe_quand_meme(engine):
    _ecrire(engine.PREFS_PATH, {"audio": {"input": "Micro"}})
    engine.save_prefs({"ui": {"sidebar": True}})                           # écrit sans avoir lu : l'ancien fichier passe d'abord
    assert engine.load_prefs() == {"ui": {"sidebar": True}}
    assert os.path.exists(engine.PREFS_PATH + ".migre")


def test_compteur_brave_migre():
    import usage
    _ecrire(usage.USAGE_PATH, {"version": 1, "month": usage.current_month(), "brave": 42})
    s = usage.UsageStore()
    assert s.brave_count() == 42 and os.path.exists(usage.USAGE_PATH + ".migre")
    assert s.add_brave() == 43 and usage.UsageStore().brave_count() == 43
    db.replace_ns("usage", {"month": "2000-01", "brave": 900})            # autre mois : remis à zéro
    assert usage.UsageStore().brave_count() == 0


def test_news_ia_vues_migrees():
    import veille
    _ecrire(veille.SEEN_PATH, {"ollama:qwen": 1766000000})
    assert veille.load_seen() == {"ollama:qwen": 1766000000}
    veille.save_seen({"ollama:qwen": 1, "hf:x": 2})
    assert veille.load_seen() == {"ollama:qwen": 1, "hf:x": 2}


def test_base_abimee_mise_de_cote(tmp_path):
    db.put("essai", "a", 1)
    db.close()
    with open(db.DB_PATH, "wb") as f: f.write(b"ceci n'est pas une base SQLite" * 100)
    for suffixe in ("-wal", "-shm"):
        if os.path.exists(db.DB_PATH + suffixe): os.remove(db.DB_PATH + suffixe)
    assert db.get("essai", "a") is None                                   # base neuve, pas de plantage
    db.put("essai", "a", 2)
    assert db.get("essai", "a") == 2
    assert [n for n in os.listdir(tmp_path) if n.startswith("athena.db.bad-")]   # l'ancienne est gardée de côté


def test_ecritures_simultanees():
    erreurs = []
    def ecrire(n):
        try:
            for i in range(50): db.put("fils", f"{n}-{i}", i)
        except Exception as e:
            erreurs.append(e)
    fils = [threading.Thread(target=ecrire, args=(n,)) for n in range(6)]
    for f in fils: f.start()
    for f in fils: f.join()
    assert erreurs == [] and len(db.get_ns("fils")) == 300


def test_rappels_migres_et_gardes():
    import reminders
    _ecrire(reminders.REMINDERS_PATH, {"version": 1, "reminders": [
        {"id": "a1", "due": 2000000000, "kind": "rappel", "text": "appeler Paul", "created": 1},
        {"id": "b2", "due": 1900000000, "kind": "minuteur", "text": "pâtes", "created": 2},
        {"due": "jamais", "text": "abîmé"}]})
    s = reminders.ReminderStore(clock=lambda: 1950000000)
    assert [i["text"] for i in s.upcoming()] == ["pâtes", "appeler Paul"]   # le rappel abîmé est ignoré
    assert os.path.exists(reminders.REMINDERS_PATH + ".migre")
    assert [i["text"] for i in s.pop_due()] == ["pâtes"]                   # sonné : retiré de la base aussi
    s.add("reveil", 2100000000, "debout")
    s.update("a1", text="appeler Paul ce soir")
    relu = reminders.ReminderStore()
    assert [(i["id"], i["text"]) for i in relu.upcoming()] == [("a1", "appeler Paul ce soir"), (relu.upcoming()[1]["id"], "debout")]
    assert relu.remove_ids(["a1"]) and [i["text"] for i in reminders.ReminderStore().upcoming()] == ["debout"]
    assert reminders.ReminderStore().cancel("all") and reminders.ReminderStore().upcoming() == []
