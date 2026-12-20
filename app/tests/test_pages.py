"""pages.py : lecture de pages web et de Wikipédia, avec un FAUX réseau (aucune requête ne part).
Les garde-fous de sécurité sont la partie la plus importante : une page piégée ne doit jamais faire lire le PC, la box ou le serveur."""
import socket

import pytest

import config
import pages


def faux_dns(monkeypatch, table):
    """Remplace la résolution des noms : table = {nom: adresse IP}."""
    def getaddrinfo(host, port, proto=0):
        if host not in table: raise OSError("nom inconnu")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (table[host], port))]
    monkeypatch.setattr(pages.socket, "getaddrinfo", getaddrinfo)


# ------------------------------------------------------------------ adresses refusées
@pytest.mark.parametrize("ip", ["127.0.0.1", "192.168.1.1", "10.0.0.5", "172.16.3.4", "169.254.169.254", "0.0.0.0", "::1", "::ffff:192.168.1.1", "fe80::1"])
def test_adresses_locales_ou_privees_refusees(monkeypatch, ip):
    faux_dns(monkeypatch, {"piege.exemple": ip})
    with pytest.raises(pages.PageError, match="locale ou privée"):
        pages.check_public_url("https://piege.exemple/page")


def test_adresse_publique_acceptee(monkeypatch):
    faux_dns(monkeypatch, {"site.exemple": "93.184.216.34"})
    pages.check_public_url("https://site.exemple/article")


@pytest.mark.parametrize("url", ["file:///C:/Windows/win.ini", "ftp://site.exemple/a", "javascript:alert(1)", "https://", "site.exemple/sans-schema"])
def test_seuls_http_et_https(url):
    with pytest.raises(pages.PageError, match="http et https"):
        pages.check_public_url(url)


def test_site_introuvable(monkeypatch):
    faux_dns(monkeypatch, {})
    with pytest.raises(pages.PageError, match="introuvable"):
        pages.check_public_url("https://inconnu.exemple/")


# ------------------------------------------------------------------ téléchargement
class Rep:
    def __init__(self, code=200, headers=None, body=b""):
        self.status_code, self.headers, self.body = code, headers or {}, body
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def iter_content(self, n):
        for i in range(0, len(self.body), n): yield self.body[i:i + n]


@pytest.fixture
def web(monkeypatch):
    """Faux sites : w.sites[url] = réponse ; w.vus = adresses demandées dans l'ordre."""
    class W: sites, vus = {}, []
    w = W()
    faux_dns(monkeypatch, {"site.exemple": "93.184.216.34", "autre.exemple": "93.184.216.35", "box.exemple": "192.168.1.254"})
    def get(url, headers=None, timeout=None, stream=False, allow_redirects=True):
        assert allow_redirects is False, "les redirections doivent être suivies à la main (revérifiées)"
        w.vus.append(url)
        r = w.sites.get(url)
        if isinstance(r, Exception): raise r
        return r or Rep(404)
    monkeypatch.setattr(pages.requests, "get", get)
    return w


PAGE = (b"<html><head><title>Titre de test</title></head><body><article><h1>Titre de test</h1>"
        + b"<p>" + "Une phrase de contenu assez longue pour être gardée par trafilatura. ".encode() * 8 + b"</p></article></body></html>")


def test_page_lue(web):
    web.sites["https://site.exemple/a"] = Rep(200, {"Content-Type": "text/html; charset=utf-8"}, PAGE)
    p = pages.fetch_page("https://site.exemple/a")
    assert "Une phrase de contenu" in p["text"] and p["title"] == "Titre de test" and p["truncated"] is False


def test_redirection_vers_la_box_refusee(web):
    web.sites["https://site.exemple/a"] = Rep(302, {"Location": "http://box.exemple/admin"})
    with pytest.raises(pages.PageError, match="locale ou privée"):
        pages.fetch_page("https://site.exemple/a")
    assert web.vus == ["https://site.exemple/a"], "la box n'est jamais contactée"


def test_redirection_relative_suivie(web):
    web.sites["https://site.exemple/a"] = Rep(301, {"Location": "/b"})
    web.sites["https://site.exemple/b"] = Rep(200, {"Content-Type": "text/html"}, PAGE)
    assert pages.fetch_page("https://site.exemple/a")["url"] == "https://site.exemple/b"


def test_trop_de_redirections(web):
    for i in range(6):
        web.sites[f"https://site.exemple/{i}"] = Rep(302, {"Location": f"https://site.exemple/{i + 1}"})
    with pytest.raises(pages.PageError, match="trop de redirections"):
        pages.fetch_page("https://site.exemple/0")
    assert len(web.vus) == 5


@pytest.mark.parametrize("ctype", ["application/pdf", "image/png", "application/zip"])
def test_pdf_et_fichiers_refuses(web, ctype):
    web.sites["https://site.exemple/f"] = Rep(200, {"Content-Type": ctype}, b"%PDF-1.7")
    with pytest.raises(pages.PageError, match="pas une page web"):
        pages.fetch_page("https://site.exemple/f")


def test_erreur_du_site_et_injoignable(web):
    with pytest.raises(pages.PageError, match="404"):
        pages.fetch_page("https://site.exemple/absent")
    web.sites["https://site.exemple/lent"] = pages.requests.exceptions.Timeout()
    with pytest.raises(pages.PageError, match="trop de temps"):
        pages.fetch_page("https://site.exemple/lent")
    web.sites["https://site.exemple/hs"] = pages.requests.exceptions.ConnectionError()
    with pytest.raises(pages.PageError, match="injoignable"):
        pages.fetch_page("https://site.exemple/hs")


def test_taille_et_longueur_limitees(web, monkeypatch):
    monkeypatch.setattr(config, "PAGE_MAX_KB", 1)
    monkeypatch.setattr(config, "PAGE_MAX_CHARS", 200)
    gros = PAGE.replace(b"</article>", b"<p>" + b"Encore du texte de la page. " * 3000 + b"</p></article>")
    web.sites["https://site.exemple/gros"] = Rep(200, {"Content-Type": "text/html"}, gros)
    p = pages.fetch_page("https://site.exemple/gros")
    assert p["truncated"] is True and len(p["text"]) <= 202 and p["text"].endswith("…")


def test_page_sans_texte(web):
    web.sites["https://site.exemple/js"] = Rep(200, {"Content-Type": "text/html"}, b"<html><body><script>app()</script></body></html>")
    with pytest.raises(pages.PageError, match="aucun texte"):
        pages.fetch_page("https://site.exemple/js")


# ------------------------------------------------------------------ Wikipédia
class Json:
    def __init__(self, data): self.data = data
    def raise_for_status(self): pass
    def json(self): return self.data


@pytest.fixture
def wiki(monkeypatch):
    """Faux Wikipédia : w.titres = résultats de la recherche ; w.textes[titre] = texte de l'article."""
    class W: titres, textes, hotes = [], {}, []
    w = W()
    def get(url, params=None, headers=None, timeout=None):
        w.hotes.append(url)
        if params.get("list") == "search":
            return Json({"query": {"search": [{"title": t} for t in w.titres]}})
        t = params["titles"]
        return Json({"query": {"pages": {"1": {"title": t, "extract": w.textes.get(t, ""), "fullurl": f"https://fr.wikipedia.org/wiki/{t}"}}}})
    monkeypatch.setattr(pages.requests, "get", get)
    monkeypatch.setattr(config, "DOC_WIKI_HOST", "fr.wikipedia.org")
    return w


def test_homonymies_sautees(wiki):
    wiki.titres = ["Mercure (homonymie)", "Mercure (dieu)", "Mercure (planète)"]
    wiki.textes = {"Mercure (dieu)": "Mercure peut désigner plusieurs choses.", "Mercure (planète)": "== Orbite ==\nMercure est la planète la plus proche du Soleil."}
    a = pages.wiki_article("Mercure")
    assert a["title"] == "Mercure (planète)" and a["text"].startswith("Orbite :"), "« == Titre == » devient « Titre : »"


def test_qui_est_exige_le_bon_nom(wiki):
    wiki.titres = ["Jean Durand", "Dupont"]
    wiki.textes = {"Jean Durand": "Jean Durand est un peintre, ami de Jean Dupont.", "Dupont": "Dupont est un nom."}
    assert pages.wiki_article("Jean Dupont", strict=True) is None
    wiki.titres = ["Charlemagne"]; wiki.textes = {"Charlemagne": "Charlemagne est un roi des Francs."}
    assert pages.wiki_article("Charlemagne", strict=True)["title"] == "Charlemagne"


def test_article_coupe_a_une_fin_de_phrase(wiki, monkeypatch):
    monkeypatch.setattr(config, "DOC_MAX_CHARS", 100)
    wiki.titres = ["Lune"]; wiki.textes = {"Lune": "La Lune est le satellite de la Terre. " * 10}
    a = pages.wiki_article("Lune")
    assert a["truncated"] and len(a["text"]) <= 100 and a["text"].endswith(".")


def test_seul_wikipedia_est_interroge(wiki, monkeypatch):
    monkeypatch.setattr(config, "DOC_WIKI_HOST", "wikipedia.org.piege.exemple")
    wiki.titres = []
    assert pages.wiki_article("Lune") is None
    assert wiki.hotes == ["https://fr.wikipedia.org/w/api.php"]


@pytest.mark.parametrize("reste,attendu", [
    ("sur Charlemagne en une cinquantaine de lignes", "Charlemagne"),
    ("de la Révolution française s'il te plaît", "la Révolution française"),
    ("moi", None), ("sur les", None), ("x", None),
    # consignes de forme après le sujet (constaté le 20/12/2026 : la demande partait chez le modèle, réponse de mémoire pleine d'erreurs)
    (" sur Charlemagne avec une introduction, trois parties (le conquérant, l'empereur, le réformateur) et une conclusion. Fais des paragraphes rédigés.",
     "Charlemagne"),
    (" sur la Révolution française, en trois parties", "la Révolution française"),
    (" sur la photosynthèse en trois parties avec des exemples", "la photosynthèse"),
    (" de Marie Curie pour mon fils de 10 ans", "Marie Curie"),
    (" sur Louis XIV (le Roi-Soleil)", "Louis XIV"),
    (" sur la Révolution française qui a eu lieu en 1789", "la Révolution française"),
    (" sur Napoléon. Insiste sur ses batailles.", "Napoléon"),
    (" sur Napoléon : sa vie, ses guerres", "Napoléon"),
    (" sur J. R. R. Tolkien", "J. R. R. Tolkien"),
    (" sur Pierre et Marie Curie", "Pierre et Marie Curie"),
    (" sur la guerre de Cent Ans", "la guerre de Cent Ans"),
    (" sur Charlemagne structuré en introduction, développement et conclusion", "Charlemagne"),
])
def test_sujet_d_un_expose(reste, attendu):
    assert pages.clean_doc_subject(reste) == attendu


def test_engine_redonne_les_noms(engine):
    assert engine.fetch_page is pages.fetch_page and engine.wiki_article is pages.wiki_article and engine.PageError is pages.PageError
