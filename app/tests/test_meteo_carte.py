"""Carte météo : données fabriquées par le code (jamais par le modèle), envoyées à l'interface et gardées dans l'historique
(fausses prévisions, aucun appel à Open-Meteo)."""
import datetime
import json

import meteo

AUJ = datetime.date.today()


def _prevision():
    days = []
    for i, code in enumerate([80, 3, 0, 61, 71, 95, 2, 45]):
        iso = (AUJ + datetime.timedelta(days=i)).isoformat()
        days.append({"date": iso, "code": code, "tmin": 5.6 + i, "tmax": 9.2 + i, "mm": [10.3, 0, 0, 4, 2, 8, 0, 0][i],
                     "prob": [100, 10, 0, 70, 60, 90, 5, 15][i], "wind": 31, "gusts": 49, "sunrise": iso + "T08:32", "sunset": iso + "T17:15"})
    return {"current": {"time": AUJ.isoformat() + "T10:00", "temp": 8.4, "feels": 5.9, "code": 80, "wind": 20, "mm": 0.4},
            "days": days, "hours": []}


def _demande(**k):
    return {"places": [], "when": "today", "weekday": None, "part": None, "focus": None, **k}


LIEU = "Lyon (Auvergne-Rhône-Alpes)"


def test_carte_du_jour():
    res = meteo.build_answer(_demande(), _prevision(), LIEU)
    d = res["data"]
    assert json.loads(json.dumps(d)) == d                                   # JSON simple : gardable dans l'historique
    assert d["place"] == "Lyon" and d["region"] == "Auvergne-Rhône-Alpes" and d["lead"] == "" and d["now"] is None
    jour = d["days"][0]
    assert jour["label"] == "Aujourd'hui" and jour["code"] == 80 and jour["desc"] == "averses"
    assert (jour["tmin"], jour["tmax"], jour["mm"], jour["prob"]) == (5.6, 9.2, 10.3, 100)
    assert (jour["sunrise"], jour["sunset"]) == ("8 h 32", "17 h 15")
    assert "Source : Open-Meteo.com" in res["text"]                         # le texte (bouton Copier) ne change pas


def test_carte_maintenant_et_question_fermee():
    d = meteo.build_answer(_demande(when="now"), _prevision(), LIEU)["data"]
    assert d["now"] == {"temp": 8.4, "feels": 5.9, "code": 80, "desc": "averses"}
    d = meteo.build_answer(_demande(when="tomorrow", focus="rain"), _prevision(), LIEU)["data"]
    assert d["lead"].startswith("Non, pas de pluie prévue demain") and d["days"][0]["label"] == "Demain"
    assert d["days"][0]["sunrise"] is None


def test_carte_plusieurs_jours():
    d = meteo.build_answer(_demande(when="week"), _prevision(), LIEU)["data"]
    assert d["span"] == "7 prochains jours" and len(d["days"]) == 7
    assert [x["label"] for x in d["days"][:3]] == ["Aujourd'hui", "Demain", "Après-demain"]
    assert meteo.build_answer(_demande(when="week", focus="snow"), _prevision(), LIEU)["data"]["lead"].startswith("Oui, de la neige")


def test_moteur_envoie_la_carte(engine, monkeypatch):
    recu = []
    m = engine.AssistantEngine({"on_weather": recu.append})
    m._log = lambda t: None
    monkeypatch.setattr(engine.meteo, "weather_answer", lambda req, *a: meteo.build_answer(req, _prevision(), LIEU))
    texte = m._quick_tools("quel temps fait-il demain ?")
    assert texte and "Demain à Lyon" in texte
    assert len(recu) == 1 and recu[0]["days"][0]["label"] == "Demain"


def test_routine_carte(engine):
    w = {"code": 80, "tmin": 5.6, "tmax": 9.2, "rain_mm": 10.3, "rain_prob": 100, "wind": 31, "gusts": 49,
         "sunrise": "2026-12-20T08:32", "sunset": "2026-12-20T17:15", "now": 7.8}
    d = engine.routine_weather_data(w, "Paris")
    assert d["place"] == "Paris" and d["now"]["temp"] == 7.8 and d["days"][0]["mm"] == 10.3 and d["days"][0]["sunset"] == "17 h 15"
    recu = []
    m = engine.AssistantEngine({"on_weather": recu.append, "on_ai_text": lambda t: None})
    m._emit_block({"title": "Météo à Paris", "body": "texte", "spoken": "", "weather": d})
    assert recu == [d]


def test_historique_garde_la_carte(tmp_path):
    import history
    d = meteo.build_answer(_demande(), _prevision(), LIEU)["data"]
    store = history.HistoryStore(str(tmp_path / "h.json"))
    cid = store.add_turn(None, "quel temps ?", "texte", [], extra={"weather": d}, keep_private=False)
    assert store.get(cid)["turns"][0]["extra"]["weather"] == d               # pas privé : gardé même sans garder_prive
