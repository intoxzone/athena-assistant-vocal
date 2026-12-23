"""Recherche web (recherche.py) avec de FAUX fournisseurs : aucune requête ne part vers Brave, Tavily ou SearXNG,
aucun crédit n'est consommé. Les clés sont de fausses valeurs posées dans l'environnement du test."""
import pytest

import brave
import config
import recherche
import tavily


@pytest.fixture
def faux(monkeypatch):
    """Faux Brave, Tavily et SearXNG. faux.appels note qui a été appelé ; faux.brave / faux.tavily / faux.searx = résultats ou exception."""
    class F:
        appels = []
        brave = [{"url": "https://a.fr/1", "title": "A1"}, {"url": "https://a.fr/2", "title": "A2"}]
        tavily = [{"url": "https://b.fr/1", "title": "B1"}, {"url": "https://a.fr/1/", "title": "doublon de A1"}]
        searx = {"results": [{"url": "https://c.fr/1", "title": "C1", "engines": ["bing"]}]}
        usage = (10, 1000)
    f = F()

    def brave_search(key, query, **kw):
        f.appels.append(("brave", key, query, kw.get("time_range")))
        if isinstance(f.brave, Exception): raise f.brave
        return list(f.brave)

    def tavily_search(key, query, **kw):
        f.appels.append(("tavily", key, query, kw.get("domains")))
        if isinstance(f.tavily, Exception): raise f.tavily
        return list(f.tavily)

    def tavily_usage(key, **kw):
        f.appels.append(("tavily_usage", key))
        return f.usage

    class Reponse:
        def raise_for_status(self): pass
        def json(self): return f.searx

    def searx_get(url, params=None, **kw):
        f.appels.append(("searxng", params.get("q"), params.get("engines")))
        return Reponse()

    monkeypatch.setattr(brave, "search", brave_search)
    monkeypatch.setattr(tavily, "search", tavily_search)
    monkeypatch.setattr(tavily, "usage", tavily_usage)
    monkeypatch.setattr(recherche.requests, "get", searx_get)
    monkeypatch.setattr(config, "MIX_TIMEOUT", 5.0)
    return f


def cles(monkeypatch, brave=True, tavily=True, searx=True):
    if brave: monkeypatch.setenv("ATHENA_BRAVE_KEY", "fausse-cle-brave")
    if tavily: monkeypatch.setenv("ATHENA_TAVILY_KEY", "fausse-cle-tavily")
    if searx:
        monkeypatch.setenv("ATHENA_SEARX_PASSWORD", "faux-mot-de-passe")
        monkeypatch.setattr(config, "SEARX_URL", "https://recherche.exemple.invalid/search")


@pytest.mark.parametrize("fournisseur, avec, attendu", [
    ("auto", dict(brave=True, tavily=True, searx=True), "searxng"),
    ("auto", dict(brave=True, tavily=True, searx=False), "brave"),
    ("auto", dict(brave=False, tavily=True, searx=False), "tavily"),
    ("mixte", dict(brave=False, tavily=True, searx=False), "mixte"),
    ("brave", dict(brave=False, tavily=True, searx=True), ""),        # fournisseur forcé mais pas configuré : rien
    ("auto", dict(brave=False, tavily=False, searx=False), ""),
])
def test_choix_du_fournisseur(monkeypatch, fournisseur, avec, attendu):
    monkeypatch.setattr(config, "SEARCH_PROVIDER", fournisseur)
    cles(monkeypatch, **avec)
    assert recherche.search_mode() == attendu


def test_mixte_alterne_les_trois_sans_doublon(monkeypatch, faux):
    cles(monkeypatch)
    data = recherche.mixed_data("prix du baril")
    urls = [r["url"] for r in data["results"]]
    assert urls[:3] == ["https://b.fr/1", "https://a.fr/1", "https://c.fr/1"]      # un de chaque fournisseur, Tavily (b) d abord
    assert "https://a.fr/1/" not in urls and len(urls) == 4                        # même page trouvée deux fois : gardée une fois
    assert ("searxng", "prix du baril", "google cse,bing") in faux.appels          # SearXNG sans Brave (déjà interrogé en direct)
    assert recherche.usage_info()["used"] == 1                                     # une requête Brave comptée


def test_mixte_un_fournisseur_en_panne(monkeypatch, faux):
    cles(monkeypatch)
    faux.brave = brave.BraveError("trop de requêtes", retry_after=30)
    data = recherche.mixed_data("prix du baril")
    assert [r["url"] for r in data["results"]][:2] == ["https://b.fr/1", "https://c.fr/1"]
    assert "unresponsive_engines" not in data                                      # les autres ont trouvé : pas une panne
    assert recherche.usage_info()["used"] == 0                                     # Brave en erreur : rien compté


def test_mixte_tout_en_panne(monkeypatch, faux):
    cles(monkeypatch, searx=False)
    faux.brave = brave.BraveError("clé refusée", fatal=True)
    faux.tavily = tavily.TavilyError("clé Tavily refusée (HTTP 401)", fatal=True)
    data = recherche.mixed_data("prix du baril")
    assert data["results"] == [] and {n for n, _ in data["unresponsive_engines"]} == {"Brave", "Tavily"}


def test_compteur_et_avertissement_de_l_interface(monkeypatch, faux):
    cles(monkeypatch, tavily=False, searx=False)
    monkeypatch.setattr(config, "SEARCH_PROVIDER", "brave")
    vus = []
    monkeypatch.setattr(recherche, "_USAGE_NOTIFY", lambda: vus.append(recherche.usage_info()["used"]))
    recherche.direct_data("a"); recherche.direct_data("b")
    assert vus == [1, 2]


def test_brave_en_pause_apres_une_cle_refusee(monkeypatch, faux, capsys):
    cles(monkeypatch, searx=False)
    monkeypatch.setattr(config, "SEARCH_PROVIDER", "brave")
    faux.brave = brave.BraveError("clé Brave refusée", fatal=True)
    data = recherche.direct_data("a")
    assert [r["url"] for r in data["results"]] == ["https://b.fr/1", "https://a.fr/1/"]      # Tavily prend le relais
    faux.appels.clear()
    recherche.direct_data("b")
    assert not [a for a in faux.appels if a[0] == "brave"]                       # Brave n'est plus appelé (pause de 24 h)
    sortie = capsys.readouterr().out
    assert "Brave en pause" in sortie and "fausse-cle" not in sortie              # jamais la clé dans le journal


def test_blocage_du_quota_brave(monkeypatch, faux):
    cles(monkeypatch)
    monkeypatch.setattr(config, "SEARCH_PROVIDER", "brave")
    monkeypatch.setattr(config, "BRAVE_WARN", 1)
    monkeypatch.setattr(config, "BRAVE_BLOCK", 2)
    assert recherche.brave_level() == 0 and recherche.searx_extra_params() == {"safesearch": 2}
    recherche.usage_store().add_brave()
    assert recherche.brave_level() == 1
    recherche.usage_store().add_brave()
    assert recherche.brave_level() == 2
    assert recherche.searx_extra_params() == {"safesearch": 2, "engines": "google cse"}            # SearXNG sans Brave
    recherche.direct_data("a")
    assert not [a for a in faux.appels if a[0] == "brave"]                        # plus aucune requête Brave
    assert [a for a in faux.appels if a[0] == "tavily"]                           # Tavily à la place


def test_chiffre_officiel_de_brave(monkeypatch):
    recherche.usage_store().add_brave()
    mois = recherche.usage_info()["month"]
    recherche.set_official_usage(18, mois)
    assert recherche.usage_info()["used"] == 18 and recherche.usage_info()["source"] == "brave"
    recherche.set_official_usage(0, mois)                                         # Brave en retard : on garde le comptage d'Athena
    assert recherche.usage_info()["used"] == 1 and recherche.usage_info()["source"] == "athena"
    recherche.set_official_usage(500, "2000-01")                                  # chiffre d'un autre mois : ignoré
    assert recherche.usage_info()["used"] == 1


def test_tavily_reserve_et_blocage(monkeypatch, faux):
    cles(monkeypatch, brave=False, searx=False)
    monkeypatch.setattr(config, "TAVILY_BLOCK", 0)                                # 0 = seulement la réserve
    faux.usage = (994, 1000)                                                      # plafond 1000 - réserve 5 = 995
    assert recherche.tavily_available() is True
    faux.usage = (995, 1000)
    recherche._tavily["checked"] = 0.0
    assert recherche.tavily_available() is False
    monkeypatch.setattr(config, "TAVILY_BLOCK", 10)
    faux.usage = (10, 1000)
    recherche._tavily["checked"] = 0.0
    assert recherche.tavily_available() is False
    assert recherche.tavily_info() == {"used": 10, "limit": 1000, "warn": config.TAVILY_WARN, "block": 10}


def test_tavily_compte_un_credit_et_previent(monkeypatch, faux):
    cles(monkeypatch, brave=False, searx=False)
    vus = []
    monkeypatch.setattr(recherche, "_TAVILY_NOTIFY", lambda: vus.append(recherche.tavily_info()["used"]))
    found, err = recherche._tavily_call("actualité (site:nasa.gov OR site:esa.int)")
    assert not err and found
    appel = [a for a in faux.appels if a[0] == "tavily"][0]
    assert appel[2] == "actualité" and appel[3] == ["nasa.gov", "esa.int"]          # sites passés à l'option officielle de Tavily
    assert vus[-1] == 11


def test_searxng_en_panne(monkeypatch, faux):
    cles(monkeypatch)
    faux.searx = {"results": [], "unresponsive_engines": [["google cse", "timeout"], ["bing", "CAPTCHA"]]}
    found, why = recherche._searx_mix_call("prix du baril")
    assert found == [] and "google cse" in why.lower()


def test_moteur_redonne_les_noms(engine):
    for nom in ("search_mode", "mixed_data", "usage_info", "brave_level", "clean_results", "via_of", "tavily_info"):
        assert getattr(engine, nom) is getattr(recherche, nom)


def test_filtre_contenus_adultes():
    """Constat du 23/12/2026 : un site pornographique dans les sources (Bing par SearXNG) : filtre strict partout."""
    import brave, tavily
    assert recherche.searx_extra_params()["safesearch"] == 2
    assert brave._params("a", 5, None, 1, "FR", "fr")["safesearch"] == "strict"
    vu = {}
    class Http:
        @staticmethod
        def post(url, json=None, headers=None, timeout=None):
            vu.update(json)
            class R:
                status_code = 200
                @staticmethod
                def json(): return {"results": []}
            return R()
    tavily.search("k", "a", http=Http)
    assert vu.get("safe_search") is True and vu.get("search_depth") == "basic"


def test_encart_brave_masque_si_brave_inutilise(monkeypatch):
    """Sans clé Brave et sans requête comptée ce mois-ci, `active` est faux (l'interface masque l'encart Brave)."""
    monkeypatch.setattr(recherche.config, "get_secret", lambda nom, defaut=None: None)
    assert recherche.usage_info()["active"] is False
    monkeypatch.setattr(recherche.config, "get_secret", lambda nom, defaut=None: "cle" if nom == recherche.config.BRAVE_KEY_ENV else None)
    assert recherche.usage_info()["active"] is True                    # clé de recherche Brave définie
    monkeypatch.setattr(recherche.config, "get_secret", lambda nom, defaut=None: None)
    recherche.usage_store().add_brave()
    assert recherche.usage_info()["active"] is True                    # déjà des requêtes Brave ce mois-ci (par exemple via SearXNG)
