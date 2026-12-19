"""Minuteurs, rappels et réveils (reminders.py) : beaucoup de ces phrases viennent de vrais essais à la voix,
mal transcrites par Whisper. Chaque bug corrigé a son test, pour qu'il ne revienne pas."""
import datetime

import pytest

import reminders as r

NOW = datetime.datetime(2026, 12, 11, 8, 0)        # un vendredi, 8 h


def parse(texte):
    return r.parse_reminder_request(texte, NOW)


@pytest.mark.parametrize("texte, secondes", [
    ("minuteur de 10 minutes", 600),
    ("Minuteurs de 30 secondes", 30),                 # pluriel entendu par Whisper (10/12/2026)
    ("Même miniature dans 30 secondes", 30),          # « minuteur » mal entendu
    ("Mets un ordre dans une minute", 60),            # mot inconnu à la place de « minuteur »
    ("minuteur d'un quart d'heure", 900),
    ("minuteur de 1 h 30", 5400),
])
def test_minuteurs(texte, secondes):
    req = parse(texte)
    assert req["action"] == "add" and req["kind"] == "minuteur"
    assert req["seconds"] == secondes
    assert req["due"] == NOW + datetime.timedelta(seconds=secondes)


@pytest.mark.parametrize("texte, quand, libelle", [
    ("Rappele-moi dans deux jours de tester.", datetime.datetime(2026, 12, 13, 8, 0), "tester"),     # un seul « l » (11/12/2026)
    ("rappelle-moi demain à 9 h d'appeler Paul", datetime.datetime(2026, 12, 12, 9, 0), "appeler Paul"),
    ("Rappel-moi dans deux jours de tester", datetime.datetime(2026, 12, 13, 8, 0), "tester"),        # le « de » ne reste pas dans le libellé
    ("rappelle-moi dans 3 jours à 10 heures de payer", datetime.datetime(2026, 12, 14, 10, 0), "payer"),
    ("rappelle-moi dans une semaine de payer le loyer", datetime.datetime(2026, 12, 18, 8, 0), "payer le loyer"),
])
def test_rappels(texte, quand, libelle):
    req = parse(texte)
    assert req["action"] == "add" and req["kind"] == "rappel"
    assert req["due"] == quand
    assert req["text"] == libelle


def test_reveil_heure_ambigue_prend_la_prochaine():
    req = parse("réveille-moi à 7 h 30")       # à 8 h, « 7 h 30 » = ce soir 19 h 30 (prochaine occurrence dans les 12 h)
    assert req["kind"] == "reveil" and req["due"] == datetime.datetime(2026, 12, 11, 19, 30)


@pytest.mark.parametrize("texte", [
    "ça me rappelle un film",
    "Rappelle-toi mon nom",
    "Le rappel de vaccin",
    "mon moniteur s'éteint dans 5 minutes",
    "Mets le chauffage dans 3 jours",            # pas de minuteur de plusieurs jours deviné
])
def test_pas_un_rappel(texte):
    assert parse(texte) is None


def test_liste():
    assert parse("quels sont mes rappels ?") == {"action": "list"}


@pytest.mark.parametrize("texte, attendu", [
    ("Retire une première appel.", {"action": "cancel", "scope": "index", "index": 1, "kind": "rappel"}),   # « appel » de Whisper (11/12/2026)
    ("supprime le deuxième rappel", {"action": "cancel", "scope": "index", "index": 2, "kind": "rappel"}),
    ("supprime le rappel de tester", {"action": "cancel", "scope": "match", "words": ["tester"], "kind": "rappel"}),
    ("annule tous mes rappels", {"action": "cancel", "scope": "all", "kind": "rappel"}),
    ("annule le minuteur", {"action": "cancel", "scope": "last", "kind": "minuteur"}),
])
def test_annulations(texte, attendu):
    assert parse(texte) == attendu


ITEMS = [{"id": "a", "kind": "rappel", "text": "tester", "due": NOW.timestamp() + 100},
         {"id": "b", "kind": "rappel", "text": "valider PySide6", "due": NOW.timestamp() + 200},
         {"id": "c", "kind": "minuteur", "text": "pâtes", "due": NOW.timestamp() + 50}]


@pytest.mark.parametrize("texte, ids, message", [
    ("supprime le premier rappel", ["a"], None),
    ("supprime le deuxième rappel", ["b"], None),
    ("supprime le cinquième rappel", [], "Tu n'as que 2 rappels en cours."),
    ("supprime le rappel de tester", ["a"], None),
    ("supprime le rappel de test", ["a"], None),            # début de mot : « test » trouve « tester »
    ("supprime le rappel de dentiste", [], "Je ne trouve aucun rappel qui correspond à « dentiste »."),
])
def test_choix_du_rappel_a_supprimer(texte, ids, message):
    choisis, probleme = r.select_for_cancel(ITEMS, parse(texte), NOW)
    assert [i["id"] for i in choisis] == ids
    assert (probleme[0] if probleme else None) == message


def test_durees():
    assert r.parse_duration("1 h 30")[0] == 5400
    assert r.parse_duration("un quart d'heure")[0] == 900
    assert r.parse_duration("quatre-vingt-dix secondes")[0] == 90
    assert r.parse_duration("2 semaines")[0] == 14 * 86400
    assert r.human_duration(5400) == "1 heure 30 minutes"
    assert r.human_duration(172800) == "2 jours"
    assert r.human_duration(60) == "1 minute"


def test_heures_dites_et_affichees():
    dimanche = datetime.datetime(2026, 12, 13, 8, 14)
    assert r.say_due(dimanche, NOW) == "dimanche 13 décembre à 8 heures 14"      # jamais « 8 h 14 » à voix haute
    assert r.describe_due(dimanche, NOW) == "dimanche 13/12 à 8 h 14"            # l'écran garde la forme courte
    assert r.say_due(datetime.datetime(2026, 12, 12, 12, 0), NOW) == "demain à midi"
    assert r.say_due(datetime.datetime(2027, 1, 1, 9, 0), NOW) == "vendredi 1er janvier à 9 heures"


def test_dates_saisies_dans_le_menu():
    assert r.parse_edit_datetime("13/12", "8h14", NOW) == datetime.datetime(2026, 12, 13, 8, 14)
    assert r.parse_edit_datetime("13-12-26", "8 h 14", NOW) == datetime.datetime(2026, 12, 13, 8, 14)
    assert r.parse_edit_datetime("10/12", "8h", NOW) == datetime.datetime(2027, 12, 10, 8, 0)     # sans année : la prochaine
    for date, heure in (("32/12", "8h"), ("bof", "8h"), ("13/12", "bof")):
        with pytest.raises(ValueError):
            r.parse_edit_datetime(date, heure, NOW)


def test_stockage(tmp_path):
    horloge = [NOW.timestamp()]
    store = r.ReminderStore(path=str(tmp_path / "rappels.json"), clock=lambda: horloge[0])
    store.add("rappel", (NOW + datetime.timedelta(minutes=5)).timestamp(), "tester")
    store.add("minuteur", (NOW + datetime.timedelta(minutes=1)).timestamp(), "pâtes")
    assert [i["text"] for i in store.upcoming()] == ["pâtes", "tester"]          # triés par heure
    assert [i["text"] for i in store.cancel("last", "minuteur")] == ["pâtes"]
    assert [i["text"] for i in store.upcoming()] == ["tester"]
    relu = r.ReminderStore(path=str(tmp_path / "rappels.json"), clock=lambda: horloge[0])
    assert [i["text"] for i in relu.upcoming()] == ["tester"]                     # écrit sur le disque


def test_fichier_abime_mis_de_cote(tmp_path):
    chemin = tmp_path / "rappels.json"
    chemin.write_text("{ pas du json", encoding="utf-8")
    store = r.ReminderStore(path=str(chemin))
    assert store.upcoming() == []
    assert (tmp_path / "rappels.json.bad").exists()
