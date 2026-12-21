"""Ville par défaut choisie dans les réglages (⚙ > Lieu) : recherche Open-Meteo (fausse), écriture de config.toml, valeurs changées tout de suite."""
import tomllib

import configurer
import meteo


class _Rep:
    def __init__(self, data): self.data = data
    def raise_for_status(self): pass
    def json(self): return self.data


RESULTATS = {"results": [
    {"name": "Saint-Denis", "latitude": -20.88231, "longitude": 55.4504, "admin1": "Réunion", "country": "France", "country_code": "FR"},
    {"name": "Saint-Denis", "latitude": 48.93564, "longitude": 2.35387, "admin2": "Seine-Saint-Denis", "admin1": "Île-de-France", "country": "France"},
    {"name": "Saint-Denis", "latitude": 48.93564, "longitude": 2.35387, "admin2": "Seine-Saint-Denis", "admin1": "Île-de-France", "country": "France"},
    {"name": "Sans coordonnées"},
    {"name": "Hors carte", "latitude": 123, "longitude": 0},
]}


def test_recherche_des_villes(monkeypatch):
    vus = []
    monkeypatch.setattr(meteo.requests, "get", lambda url, params=None, **k: vus.append(params) or _Rep(RESULTATS))
    res = meteo.search_places("  Saint-Denis ")
    assert [r["detail"] for r in res] == ["Réunion, France", "Seine-Saint-Denis, Île-de-France, France"]      # doublon et données abîmées écartés
    assert res[0]["lat"] == -20.8823 and vus[0]["name"] == "Saint-Denis"
    assert meteo.search_places("a") == [] and len(vus) == 1                                                # trop court : aucune requête


def test_recherche_en_panne(monkeypatch):
    def panne(*a, **k): raise meteo.requests.exceptions.ConnectionError()
    monkeypatch.setattr(meteo.requests, "get", panne)
    try:
        meteo.search_places("Lyon")
        assert False
    except meteo.MeteoError as e:
        assert "injoignable" in str(e)


def test_nombres_modifiables_dans_config():
    texte = '[routine]\nlatitude  = 48.8566   # Paris\nlongitude = -2.35\nactif = true\n'
    nouveau = configurer.modifier_toml(texte, "routine", {"latitude": 45.758, "longitude": 4.8349, "actif": False})
    assert nouveau == '[routine]\nlatitude  = 45.758   # Paris\nlongitude = 4.8349\nactif = false\n'


def test_ville_enregistree(engine, monkeypatch, tmp_path):
    cfg = tmp_path / "config.toml"
    cfg.write_bytes(b'[emploi]\r\nville = "Paris"   # ma ville\r\n\r\n[routine]\r\nlatitude  = 48.8566\r\nlongitude = 2.3522\r\n')
    monkeypatch.setattr(engine, "CONFIG_PATH", str(cfg))
    for nom in ("JOB_CITY", "ROUTINE_LAT", "ROUTINE_LON"):
        monkeypatch.setattr(engine, nom, getattr(engine, nom)); monkeypatch.setattr(engine.config, nom, getattr(engine.config, nom))
    assert engine.set_home_place("Lyon", 45.75801, 4.83487) is True
    brut = cfg.read_bytes()
    assert b"\r\n" in brut and not brut.startswith(b"\xef\xbb\xbf") and b"# ma ville" in brut
    d = tomllib.loads(brut.decode())
    assert d == {"emploi": {"ville": "Lyon"}, "routine": {"latitude": 45.758, "longitude": 4.8349}}
    assert engine.home_place() == {"name": "Lyon", "lat": 45.758, "lon": 4.8349}
    assert engine.config.JOB_CITY == "Lyon" and engine.config.ROUTINE_LON == 4.8349                    # lu aussi par emploi.py


def test_ville_config_absente_ou_abimee(engine, monkeypatch, tmp_path):
    for nom in ("JOB_CITY", "ROUTINE_LAT", "ROUTINE_LON"):
        monkeypatch.setattr(engine, nom, getattr(engine, nom)); monkeypatch.setattr(engine.config, nom, getattr(engine.config, nom))
    cfg = tmp_path / "config.toml"
    monkeypatch.setattr(engine, "CONFIG_PATH", str(cfg))
    assert engine.set_home_place("Lyon", 45.758, 4.8349) is True and tomllib.loads(cfg.read_text())["routine"]["latitude"] == 45.758
    cfg.write_text("[emploi\nville = ")
    assert engine.set_home_place("Paris", 48.8566, 2.3522) is False and cfg.read_text() == "[emploi\nville = "
    assert engine.JOB_CITY == "Paris"                                                                    # vaut quand même pour ce lancement
    for mauvais in (("", 1, 1), ("X", 95, 0), ("X", 0, 200)):
        try:
            engine.set_home_place(*mauvais)
            assert False, mauvais
        except ValueError:
            pass


def test_ouverture_agrandie(engine, monkeypatch, tmp_path):
    cfg = tmp_path / "config.toml"
    cfg.write_text('[affichage]\nagrandie = true   # choix\ntaille_fenetre = 73\n', encoding="utf-8")
    monkeypatch.setattr(engine, "CONFIG_PATH", str(cfg))
    monkeypatch.setattr(engine, "WINDOW_MAXIMIZED", True); monkeypatch.setattr(engine.config, "WINDOW_MAXIMIZED", True)
    assert engine.set_window_maximized(False) is True
    assert tomllib.loads(cfg.read_text(encoding="utf-8")) == {"affichage": {"agrandie": False, "taille_fenetre": 73}}
    assert "# choix" in cfg.read_text(encoding="utf-8") and engine.WINDOW_MAXIMIZED is False and engine.config.WINDOW_MAXIMIZED is False
