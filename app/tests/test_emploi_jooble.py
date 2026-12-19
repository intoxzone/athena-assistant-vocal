"""Offres d'emploi : Jooble (avec un FAUX Jooble, aucune requête ne part) puis recherche web en secours ; France Travail retiré.
La clé est une fausse valeur posée dans l'environnement du test : on vérifie qu'elle n'apparaît jamais dans un message ni dans le journal."""
import contextlib
import io
import time

import pytest

import config
import emploi
import jooble

CLE = "cle-de-test-1234-secrete"

OFFRE = {"title": "Cariste <b>H/F</b>", "location": "Paris (75)", "snippet": "&nbsp;Conduite de <b>chariots</b> &amp; préparation&nbsp;",
         "salary": "13 €/heure", "source": "www.meteojob.com", "type": "Intérimaire", "link": "https://fr.jooble.org/away/123",
         "company": "Société A", "updated": "2026-12-10T00:10:00.8600000", "id": 1}


class Reponse:
    def __init__(self, code=200, data=None):
        self.status_code, self._data = code, data
    def json(self):
        if isinstance(self._data, Exception): raise self._data
        return self._data


class FauxHttp:
    """Remplace `requests` dans jooble.search : note les appels, renvoie la réponse prévue."""
    def __init__(self, reponse):
        self.reponse, self.appels = reponse, []
    def post(self, url, json=None, headers=None, timeout=None):
        self.appels.append((url, json))
        if isinstance(self.reponse, Exception): raise self.reponse
        return self.reponse


# ------------------------------------------------------------------ jooble.py seul
def test_recherche_et_nettoyage():
    http = FauxHttp(Reponse(200, {"totalCount": 2, "jobs": [OFFRE, dict(OFFRE, link="javascript:alert(1)")]}))
    jobs = jooble.search(CLE, "cariste", "Paris", radius=5, http=http)
    url, corps = http.appels[0]
    assert url == "https://fr.jooble.org/api/" + CLE
    assert corps["keywords"] == "cariste" and corps["location"] == "Paris" and corps["radius"] == "4"
    assert len(jobs) == 1, "un lien qui n'est pas http(s) est écarté"
    j = jobs[0]
    assert j["title"] == "Cariste H/F" and j["snippet"] == "Conduite de chariots & préparation"
    assert j["source"] == "meteojob.com" and j["date"] == "2026-12-10" and j["salary"] == "13 €/heure"


@pytest.mark.parametrize("km,attendu", [(0, 0), (5, 4), (12, 8), (30, 26), (200, 80), (-3, 0), ("x", 0)])
def test_rayons_acceptes_par_jooble(km, attendu):
    assert jooble.snap_radius(km) == attendu


@pytest.mark.parametrize("code,fatal,quota", [(403, True, False), (401, True, False), (404, True, False), (429, False, True), (500, False, False)])
def test_erreurs_sans_la_cle(code, fatal, quota):
    with pytest.raises(jooble.JoobleError) as e:
        jooble.search(CLE, "cariste", "Paris", http=FauxHttp(Reponse(code, {})))
    assert e.value.fatal == fatal and e.value.quota == quota
    assert CLE not in str(e.value)


def test_reseau_en_panne_sans_la_cle():
    class Panne(Exception): pass
    with pytest.raises(jooble.JoobleError) as e:
        jooble.search(CLE, "x", "Paris", http=FauxHttp(Panne(f"Max retries exceeded with url: /api/{CLE}")))
    assert CLE not in str(e.value) and "injoignable" in str(e.value)


def test_reponse_illisible():
    for data in (ValueError("pas du JSON"), {"rien": 1}, ["liste"]):
        with pytest.raises(jooble.JoobleError):
            jooble.search(CLE, "x", "Paris", http=FauxHttp(Reponse(200, data)))


# ------------------------------------------------------------------ dans le moteur
@pytest.fixture
def moteur(engine, monkeypatch):
    """Moteur sans voix ni modèle ; faux Jooble et fausse recherche web. m.appels note qui a été appelé."""
    with contextlib.redirect_stdout(io.StringIO()):
        m = engine.AssistantEngine({})
    m.journal, m.appels = [], []
    m.jooble = [OFFRE]
    m.web = [{"title": "Offre d'emploi Cariste - Paris", "site": "indeed.fr", "url": "https://indeed.fr/1", "snippet": "Cariste à Paris"}]
    monkeypatch.setattr(m, "_log", lambda msg: m.journal.append(msg))
    monkeypatch.setattr(m, "_set_status", lambda s: None)

    def faux_jooble(key, keywords, location, radius=0, count=20, page=1, http=None, timeout=15):
        m.appels.append(("jooble", key, keywords, location))
        if isinstance(m.jooble, Exception): raise m.jooble
        return [jooble._job(x) for x in m.jooble]

    def faux_web(keywords, city, contract=None, limit=None):
        m.appels.append(("web", keywords, city, contract))
        return list(m.web)

    monkeypatch.setattr(jooble, "search", faux_jooble)
    monkeypatch.setattr(engine, "search_jobs_web", faux_web)
    monkeypatch.setattr(emploi, "_lookup_commune", lambda nom: ("69123", "Lyon") if nom == "lyon" else None)
    monkeypatch.setattr(engine, "JOB_CITY", "Paris")
    monkeypatch.setattr(config, "JOOBLE_ACTIVE", True)
    return m


def test_jooble_d_abord_avec_cartes(moteur, monkeypatch):
    monkeypatch.setenv("ATHENA_JOOBLE_KEY", CLE)
    texte = moteur._job_search("cherche des offres d'emploi de cariste")
    assert moteur.appels == [("jooble", CLE, "cariste", "Paris")], "pas de recherche web quand Jooble répond"
    assert "1 offre pour « cariste » autour de Paris" in texte and "Jooble" in texte
    carte = moteur._sources[0]
    assert carte["kind"] == "offre" and carte["via"] == "Jooble" and carte["url"] == OFFRE["link"]
    assert carte["subtitle"] == "Société A · Paris (75) · meteojob.com"
    assert carte["snippet"].startswith("Intérimaire · 13 €/heure · publiée le 10/12 — Conduite de chariots")
    assert not any(CLE in ligne for ligne in moteur.journal), "la clé ne doit jamais être dans le journal"


def test_sans_cle_recherche_web(moteur):
    texte = moteur._job_search("cherche des offres d'emploi de cariste")
    assert [a[0] for a in moteur.appels] == ["web"]
    assert texte.startswith("Résultats de la recherche web") and moteur._sources[0].get("via") is None


def test_jooble_desactive_dans_la_config(moteur, monkeypatch, engine):
    monkeypatch.setenv("ATHENA_JOOBLE_KEY", CLE)
    monkeypatch.setattr(config, "JOOBLE_ACTIVE", False)
    moteur._job_search("cherche des offres d'emploi de cariste")
    assert [a[0] for a in moteur.appels] == ["web"]


def test_limite_du_jour_puis_pause_jusqu_a_minuit(moteur, monkeypatch, engine):
    monkeypatch.setenv("ATHENA_JOOBLE_KEY", CLE)
    moteur.jooble = jooble.JoobleError("limite du jour de Jooble atteinte (HTTP 429)", quota=True)
    texte = moteur._job_search("cherche des offres d'emploi de cariste")
    assert [a[0] for a in moteur.appels] == ["jooble", "web"]
    assert texte.startswith("Jooble indisponible (limite du jour")
    fin = emploi._jooble_pause["until"]
    assert fin > time.time() and fin % 86400 == 60, "pause jusqu'à minuit UTC (+ 1 min)"
    moteur.appels.clear()
    moteur._job_search("cherche des offres d'emploi de cariste")
    assert [a[0] for a in moteur.appels] == ["web"], "pendant la pause, Jooble n'est plus appelé"


def test_cle_refusee_pause_24_heures(moteur, monkeypatch, engine):
    monkeypatch.setenv("ATHENA_JOOBLE_KEY", CLE)
    moteur.jooble = jooble.JoobleError("clé Jooble refusée (HTTP 403)", fatal=True)
    moteur._job_search("cherche des offres d'emploi de cariste")
    assert emploi._jooble_pause["until"] - time.time() > 23 * 3600


def test_aucune_offre_jooble_puis_web(moteur, monkeypatch):
    monkeypatch.setenv("ATHENA_JOOBLE_KEY", CLE)
    moteur.jooble = []
    texte = moteur._job_search("cherche des offres d'emploi de cariste")
    assert [a[0] for a in moteur.appels] == ["jooble", "web"] and texte.startswith("Jooble n'a trouvé aucune offre")


def test_contrat_cherche_et_filtre(moteur, monkeypatch):
    monkeypatch.setenv("ATHENA_JOOBLE_KEY", CLE)
    moteur.jooble = [dict(OFFRE, type="CDD", link="https://fr.jooble.org/away/1"), dict(OFFRE, type="CDI", link="https://fr.jooble.org/away/2"),
                     dict(OFFRE, type="", link="https://fr.jooble.org/away/3")]
    texte = moteur._job_search("annonces de boulot à Lyon en CDI")
    assert moteur.appels[0] == ("jooble", CLE, "CDI", "Lyon"), "le contrat est ajouté aux mots cherchés, la ville dite est utilisée"
    assert [c["url"][-1] for c in moteur._sources] == ["2", "3"], "un CDD est écarté, un type inconnu est gardé"
    assert "en CDI autour de Lyon" in texte


def test_interim_dit_en_clair(moteur, monkeypatch, engine):
    monkeypatch.setenv("ATHENA_JOOBLE_KEY", CLE)
    moteur._job_search("cherche des offres d'emploi de cariste en interim")
    assert moteur.appels[0][2] == "cariste intérim"
    assert emploi.contract_label("MIS") == "intérim" and emploi.contract_matches("MIS", "Intérimaire")
    assert engine.contract_label is emploi.contract_label, "engine redonne les noms d'emploi.py"


def test_plus_recentes_d_abord(moteur, monkeypatch):
    monkeypatch.setenv("ATHENA_JOOBLE_KEY", CLE)
    moteur.jooble = [dict(OFFRE, updated="2026-12-01", link="https://x.fr/a"), dict(OFFRE, updated="2026-12-15", link="https://x.fr/b"),
                     dict(OFFRE, updated="", link="https://x.fr/c")]
    moteur._job_search("cherche des offres d'emploi de cariste")
    assert [c["url"][-1] for c in moteur._sources] == ["b", "a", "c"]


def test_oral_une_seule_phrase(moteur, monkeypatch):
    monkeypatch.setenv("ATHENA_JOOBLE_KEY", CLE)
    dit = []
    monkeypatch.setattr(moteur, "_say", dit.append)
    moteur.mode = "oral"
    moteur._job_search("cherche des offres d'emploi de cariste")
    assert dit == ["J'affiche les offres."]


# ------------------------------------------------------------------ France Travail retiré
def test_france_travail_retire(engine):
    for nom in ("fetch_jobs", "_ft_get_token", "_FT_SEARCH_URL", "JOB_SOURCE", "JOB_COMMUNE"):
        assert not hasattr(engine, nom), nom
    assert not hasattr(config, "JOB_SOURCE") and not hasattr(config, "JOB_COMMUNE")


def test_anciens_reglages_ignores_sans_message(tmp_path, monkeypatch):
    """Un ancien config.toml avec source et commune_insee : aucun message « clé inconnue », le reste est lu."""
    import importlib.util
    f = tmp_path / "config.toml"
    f.write_text('[emploi]\nsource = "web"\ncommune_insee = "75056"\nville = "Lyon"\njooble = false\nfaute = 1\n', encoding="utf-8")
    monkeypatch.setenv("ATHENA_CONFIG", str(f))
    spec = importlib.util.spec_from_file_location("config_essai_emploi", config.__file__)
    mod = importlib.util.module_from_spec(spec)
    sortie = io.StringIO()
    with contextlib.redirect_stdout(sortie):
        spec.loader.exec_module(mod)
    texte = sortie.getvalue()
    assert "source" not in texte and "commune_insee" not in texte
    assert "clé inconnue ignorée : faute" in texte, "une vraie faute de frappe est toujours signalée"
    assert mod.JOB_CITY == "Lyon" and mod.JOOBLE_ACTIVE is False


def test_assistant_de_configuration_essaie_la_cle(monkeypatch):
    import configurer
    monkeypatch.setattr(jooble, "search", lambda *a, **k: [{"title": "x"}])
    assert configurer.tester_jooble(CLE) == ("ok", "clé acceptée (offres reçues)")
    def refus(*a, **k): raise jooble.JoobleError("clé Jooble refusée (HTTP 403)", fatal=True)
    monkeypatch.setattr(jooble, "search", refus)
    assert configurer.tester_jooble(CLE)[0] == "erreur"
    def limite(*a, **k): raise jooble.JoobleError("limite du jour de Jooble atteinte (HTTP 429)", quota=True)
    monkeypatch.setattr(jooble, "search", limite)
    assert configurer.tester_jooble(CLE)[0] == "reserve", "limite du jour : la clé est gardée quand même"
