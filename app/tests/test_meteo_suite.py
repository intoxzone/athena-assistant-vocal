"""Questions de suite après une météo : « et demain ? », « et les 3 prochains jours ? », « je suis à Lyon » (constaté le 21/12/2026 :
la suite partait en recherche web, puis le modèle inventait). Fausses prévisions, aucun appel à Open-Meteo."""
import time

import meteo
from test_meteo_carte import LIEU, _prevision

AVANT = meteo.parse_weather_request("Quel temps fait-il ?")


def _suite(s, last=AVANT):
    r = meteo.parse_weather_followup(s, last)
    return r and (r["places"], r["when"], r.get("ndays"), r.get("offset"))


def test_suites_reconnues():
    assert _suite("et les 3 prochains jours ?") == ([], "week", 3, None)
    assert _suite("les trois prochains jours") == ([], "week", 3, None)
    assert _suite("et demain ?") == ([], "tomorrow", None, None)
    assert _suite("demain ?") == ([], "tomorrow", None, None)
    assert _suite("et dans 3 jours ?") == ([], "plus", None, 3)
    assert _suite("je suis à Lyon") == (["Lyon"], "now", None, None)
    assert _suite("et à Bordeaux ?") == (["Bordeaux"], "now", None, None)
    assert _suite("et ce week-end à Paris ?") == (["Paris"], "weekend", None, None)
    assert _suite("demain à Lyon ?") == (["Lyon"], "tomorrow", None, None)


def test_le_lieu_et_le_jour_sont_repris():
    avant = meteo.parse_weather_request("quel temps demain à Lyon ?")
    assert _suite("et à Bordeaux ?", avant) == (["Bordeaux"], "tomorrow", None, None)      # le jour d'avant est gardé
    assert _suite("et samedi ?", avant)[:2] == (["Lyon"], "weekday")                        # le lieu d'avant est gardé
    pluie = meteo.parse_weather_request("va-t-il pleuvoir demain ?")
    assert meteo.parse_weather_followup("et à Paris ?", pluie)["focus"] == "rain"


def test_messages_ordinaires_non_pris():
    for s in ["c'est quoi le programme de la semaine ?", "demain je vais chez le médecin", "je pars demain", "on se voit samedi ?",
              "tu fais quoi ce soir ?", "merci beaucoup", "et toi ?", "raconte-moi une blague"]:
        assert meteo.parse_weather_followup(s, AVANT) is None, s
    assert meteo.parse_weather_followup("et demain ?", None) is None                         # sans météo juste avant : rien


def test_n_jours_et_dans_n_jours():
    d = meteo.build_answer(meteo._parse("les 3 prochains jours"), _prevision(), LIEU)
    assert len(d["data"]["days"]) == 3 and d["data"]["span"] == "3 prochains jours" and "3 prochains jours" in d["text"]
    d = meteo.build_answer(meteo._parse("dans 3 jours"), _prevision(), LIEU)["data"]
    assert len(d["days"]) == 1 and d["days"][0]["code"] == 61                                # 4e jour des fausses prévisions


def _moteur(engine, monkeypatch, vus):
    m = engine.AssistantEngine({"on_weather": lambda d: None})
    m._log = lambda t: None

    def faux(req, *a):
        vus.append(req)
        if req["places"] and req["places"][0] == "le travail": raise meteo.PlaceNotFound("je ne trouve pas le lieu « le travail »")
        return meteo.build_answer(req, _prevision(), LIEU)
    monkeypatch.setattr(engine.meteo, "weather_answer", faux)
    return m


def test_moteur_suite_puis_oubli(engine, monkeypatch):
    vus = []
    m = _moteur(engine, monkeypatch, vus)
    assert m._quick_tools("quel temps fait-il ?") and m._last_weather
    last = m._last_weather[0]
    assert "3 prochains jours" in m._quick_tools("et les 3 prochains jours ?", last)
    assert vus[-1]["ndays"] == 3 and "followup" not in m._last_weather[0]
    assert m._quick_tools("et pour le travail ?", m._last_weather[0]) is None              # lieu inconnu : chemin normal, sans erreur
    assert m._quick_tools("et demain ?") is None                                             # pas de météo juste avant : rien


def test_moteur_suite_expire(engine, monkeypatch):
    m = _moteur(engine, monkeypatch, [])
    m._quick_tools("quel temps fait-il ?")
    req, _ = m._last_weather
    m._last_weather = (req, time.monotonic() - engine.WEATHER_FOLLOW_S - 1)
    assert engine.WEATHER_FOLLOW_S == 600
    m.reset_conversation()
    assert m._last_weather is None                                                           # nouvelle discussion : oubliée


def test_reste_de_la_semaine_pas_un_lieu():
    # constaté le 21/12/2026 : « Et pour le reste de la semaine ? » donnait la météo du village « Le Reste » (Bretagne)
    assert _suite("Et pour le reste de la semaine ?") == ([], "week", None, None)
    assert meteo.parse_weather_request("quel temps pour le reste de la semaine ?")["places"] == []
    assert _suite("et pour la suite ?")[:2] == ([], "week")
    assert _suite("et les jours suivants ?")[:2] == ([], "week")
    assert _suite("et pour la fin de semaine ?")[:2] == ([], "weekend")
    assert meteo.parse_weather_request("quel temps fait-il à la maison ?")["places"] == []
    assert meteo.parse_weather_followup("et pour la fin du film ?", AVANT) is None
    assert meteo.parse_weather_request("quel temps au Reste ?")["places"][0] == "Le Reste"     # dit exprès : gardé
    assert meteo.parse_weather_request("météo à La Suze-sur-Sarthe")["places"] == ["La Suze-sur-Sarthe"]
