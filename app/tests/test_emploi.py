"""emploi.py : recherche web des offres (faux fournisseurs, aucune requête ne part), découpage des demandes, titres et cartes."""
import pytest

import config
import emploi
import recherche


def res(url, title, content=""):
    return {"url": url, "title": title, "content": content}


@pytest.fixture
def web(monkeypatch):
    """Recherche web en mode direct (Brave/Tavily) avec de fausses pages de résultats. w.pages[n] = résultats de la page n."""
    class W:
        appels, pages, echecs = [], {}, {}
    w = W()
    monkeypatch.setattr(recherche, "search_mode", lambda mixed=True: "brave")
    def direct_data(q, time_range, count, page):
        w.appels.append((q, time_range, page))
        return {"results": list(w.pages.get(page, [])), "unresponsive_engines": w.echecs.get(page, [])}
    monkeypatch.setattr(recherche, "direct_data", direct_data)
    monkeypatch.setattr(config, "JOB_SITES", ["indeed.fr", "hellowork.com"])
    monkeypatch.setattr(config, "JOB_MAX", 5)
    return w


def test_ville_filtree_sites_d_emploi_d_abord(web):
    web.pages[1] = [res("https://blog.exemple.fr/a", "Cariste à Lyon : notre avis"),            # ni site d'emploi ni mot « emploi » : écarté
                    res("https://www.monjob-lyon.fr/1", "Cariste Lyon"),                         # site d'emploi probable : après les sites connus
                    res("https://fr.indeed.fr/2", "Offre d'emploi Cariste - Lyon - Indeed", "Lyon 7e"),
                    res("https://www.hellowork.com/3", "Cariste H/F", "Marseille"),            # ne parle pas de Lyon : écarté
                    res("javascript:alert(1)", "Cariste Lyon")]
    out = emploi.search_jobs_web("cariste", "Lyon", "MIS")
    assert [o["url"] for o in out] == ["https://fr.indeed.fr/2", "https://www.monjob-lyon.fr/1"]
    assert out[1]["site"] == "monjob-lyon.fr"
    q, periode, page = web.appels[0]
    assert q == 'offres emploi cariste intérim "Lyon"' and periode == "month" and page == 1, "le contrat est cherché en clair"


def test_deuxieme_page_si_la_premiere_ne_suffit_pas(web):
    web.pages[1] = [res("https://fr.indeed.fr/1", "Cariste Lyon")]
    web.pages[2] = [res("https://fr.indeed.fr/2", "Magasinier Lyon")]
    out = emploi.search_jobs_web("", "Lyon")
    assert [a[2] for a in web.appels] == [1, 2] and len(out) == 2


def test_limite_lue_au_moment_de_l_appel(web, monkeypatch):
    web.pages[1] = [res(f"https://fr.indeed.fr/{i}", f"Cariste Lyon {i}") for i in range(8)]
    monkeypatch.setattr(config, "JOB_MAX", 3)
    assert len(emploi.search_jobs_web("cariste", "Lyon")) == 3


def test_recherche_en_panne(web):
    web.echecs[1] = [["braveapi", "délai dépassé"]]
    with pytest.raises(emploi.JobError, match="en panne"):
        emploi.search_jobs_web("cariste", "Lyon")


def test_sans_fournisseur(monkeypatch):
    monkeypatch.setattr(recherche, "search_mode", lambda mixed=True: "")
    with pytest.raises(emploi.JobError):
        emploi.search_jobs_web("cariste", "Lyon")


def test_searxng_injoignable(monkeypatch):
    monkeypatch.setattr(recherche, "search_mode", lambda mixed=True: "searxng")
    monkeypatch.setattr(config, "SEARX_URL", "https://searx.exemple.invalid")
    def panne(*a, **k): raise emploi.requests.exceptions.ConnectionError("injoignable")
    monkeypatch.setattr(emploi.requests, "get", panne)
    with pytest.raises(emploi.JobError, match="injoignable"):
        emploi.search_jobs_web("cariste", "Lyon")


@pytest.mark.parametrize("titre,site,attendu", [
    ("Offre d'emploi Manutentionnaire (H/F) - 24 - Périgueux - 216CKHV", "", ("Manutentionnaire (H/F)", "Périgueux")),
    ("Cariste H/F - Lyon - Indeed", "fr.indeed.com", ("Cariste H/F", "Lyon")),
    ("Cariste", "", ("Cariste", "")),
])
def test_titres_nettoyes(titre, site, attendu):
    assert emploi.clean_offer_title(titre, site) == attendu


def test_texte_coupe_et_carte():
    assert emploi.short_text("un deux trois quatre", 12) == "un deux…"
    assert emploi.offer_card("T", "S", "E", "https://x.fr") == {"title": "T", "url": "https://x.fr", "kind": "offre", "subtitle": "S", "snippet": "E"}


def test_ville_inconnue_signalee(monkeypatch):
    monkeypatch.setattr(emploi, "_lookup_commune", lambda nom: None)
    assert emploi.parse_job_request("cherche un job à Plouf en CDD") == ("", "CDD", None, "plouf")


def test_recherche_de_commune(monkeypatch):
    class R:
        def raise_for_status(self): pass
        def json(self): return [{"nom": "Saint-Étienne-de-Fursac", "code": "23192"}, {"nom": "Saint-Étienne", "code": "42218"}]
    vus = []
    monkeypatch.setattr(emploi.requests, "get", lambda url, params=None, timeout=None: vus.append(params) or R())
    assert emploi._lookup_commune("saint etienne") == ("42218", "Saint-Étienne"), "le nom doit correspondre exactement"
    assert vus[0]["nom"] == "saint etienne"


def test_deuxieme_ville_pas_prise_pour_un_metier(monkeypatch):
    monkeypatch.setattr(emploi, "_lookup_commune", lambda nom: {"lyon": ("69123", "Lyon"), "marseille": ("13055", "Marseille")}.get(nom))
    extras = []
    assert emploi.parse_job_request("cherche un job à Lyon en CDI à Marseille", extras) == ("", "CDI", ("69123", "Lyon"), None)
    assert extras == ["marseille"]
    assert emploi.parse_job_request("cherche un job de cariste à temps plein à Lyon") == ("cariste", None, ("69123", "Lyon"), None), \
        "« temps plein » n'est pas une ville : Lyon est trouvée"
