"""Recherche web (requêtes, périodes, sites, mélange des fournisseurs) et textes affichés ou prononcés."""
import pytest

import routines


# --- Requêtes et périodes ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("texte, periode, requete", [
    ("quels sont les actualités en france cette semaine concernant les présidentielle ?", "week",
     "actualités france cette semaine concernant présidentielle"),            # « quels », « sont », « les » retirés (11/12/2026)
    ("Actualité dans le monde", "week", "Actualité monde"),
    ("prix du brent aujourd'hui", "day", "prix brent aujourd hui"),
    ("résultats ce mois", "month", "résultats mois"),
    ("météo demain", None, "météo demain"),
])
def test_requetes(engine, texte, periode, requete):
    assert engine.query_time_range(texte) == periode
    assert engine.simplify_query(texte) == requete


def test_resultats_nettoyes(engine):
    assert engine.clean_result_text("d&#x27;ingrates <strong>gras</strong> &amp;amp; co") == "d'ingrates gras & co"   # 11/12/2026
    assert engine.clean_result_text("2 < 3 et 5 > 4") == "2 < 3 et 5 > 4"            # pas des balises


# --- Sites ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("texte, sites", [
    ("résume l'actualité de lecanardenchaine.fr", ["lecanardenchaine.fr"]),
    ("que dit nasa.gov sur Mars", ["nasa.gov"]),
    ("le site politique-france.info", ["politique-france.info"]),
    ("écris à jean@exemple.fr", []),                 # une adresse mail n'est pas un site
    ("j'utilise node.js", []),
])
def test_sites_cites(engine, texte, sites):
    assert engine.sites_in_text(texte) == sites


def test_requete_limitee_aux_sites(engine):
    assert engine.site_query("astronomie", ["esa.int", "nasa.gov"]) == "astronomie (site:esa.int OR site:nasa.gov)"
    assert engine.site_query("x", ["a.fr"]) == "x site:a.fr"


def test_sites_saisis_dans_une_routine():
    assert routines.parse_sites("https://www.nasa.gov/missions, esa.int, cieletespace.fr") == (["nasa.gov", "esa.int", "cieletespace.fr"], [])
    assert routines.parse_sites("pas un site, a.fr")[0] == ["a.fr"]
    assert routines.on_sites("https://science.nasa.gov/x", ["nasa.gov"])            # sous-domaine accepté
    assert not routines.on_sites("https://fakenasa.gov/x", ["nasa.gov"])            # imitations refusées
    assert not routines.on_sites("https://nasa.gov.evil.com/", ["nasa.gov"])


def test_pages_d_accueil_et_rubriques(engine):
    assert engine.is_section_page("https://www.franceinfo.fr/")
    assert engine.is_section_page("https://www.franceinfo.fr/politique/")
    assert not engine.is_section_page("https://www.franceinfo.fr/politique/article-sur-le-budget-2027_123.html")


def test_sources_alternees_par_site(engine):
    """« franceinfo partout » (19/12/2026) : un site après l'autre, les articles avant les pages d'accueil."""
    res = [{"url": "https://franceinfo.fr/"}, {"url": "https://franceinfo.fr/p/a-b-c-d_1.html"},
           {"url": "https://franceinfo.fr/x/y-1.html"}, {"url": "https://lecanardenchaine.fr/a/z-2.html"}]
    rang, comptes = engine.balance_by_site(res, ["franceinfo.fr", "lecanardenchaine.fr"])
    assert [x["url"] for x in rang] == ["https://franceinfo.fr/p/a-b-c-d_1.html", "https://lecanardenchaine.fr/a/z-2.html",
                                        "https://franceinfo.fr/x/y-1.html", "https://franceinfo.fr/"]
    assert comptes == {"franceinfo.fr": 3, "lecanardenchaine.fr": 1}


def test_recherche_mixte_alternee_sans_doublon(engine):
    listes = [[{"url": "https://a.fr/1"}, {"url": "https://b.fr/2"}],
              [{"url": "https://c.fr/3"}, {"url": "https://a.fr/1"}],
              [{"url": "https://d.fr/4"}, {"url": "ftp://e.fr/5"}]]
    assert [x["url"] for x in engine.interleave_results(listes)] == ["https://a.fr/1", "https://c.fr/3", "https://d.fr/4", "https://b.fr/2"]


def test_moteurs_des_sources(engine):
    assert engine.engines_label(["google cse", "braveapi"]) == "Google + Brave"
    assert engine.engines_label(["tavily"]) == "Tavily"
    assert engine.engines_label([]) == ""


# --- Textes prononcés et affichés ----------------------------------------------------------------------------------
@pytest.mark.parametrize("texte, dit", [
    ("8 h 14", "8 heures 14"),           # Kokoro disait « 8 lettre H 14 » (11/12/2026)
    ("8h14", "8 heures 14"),
    ("14h", "14 heures"),
    ("1 h", "1 heure"),
    ("9 h 05", "9 heures 5"),
    ("90 km/h", "90 km/h"),
    ("24h/24", "24h/24"),
    ("3 hommes", "3 hommes"),
    ("5 hPa", "5 hPa"),
])
def test_heures_prononcees(engine, texte, dit):
    assert engine.say_hours(texte) == dit


def test_prononciations(engine, monkeypatch):
    monkeypatch.setattr(engine, "PRONUNCIATIONS", ["web=ouèb"])
    assert engine.apply_pronunciations("Le web à 8 h 14") == "Le ouèb à 8 heures 14"


def test_texte_pour_la_voix(engine):
    assert engine.clean_for_tts("**Gras** et `code` # titre https://a.fr d&#x27;accord 😀") == "Gras et code titre d'accord"


def test_paragraphes_aeres(engine):
    assert engine.tidy_text("Une. Deux. Trois. Quatre. Cinq.") == "Une. Deux.\n\nTrois. Quatre. Cinq."
    assert engine.tidy_text("M. Dupont arrive. Il est là. Dr. Who aussi. Fin (p. 1) ici.") == \
        "M. Dupont arrive. Il est là.\n\nDr. Who aussi. Fin (p. 1) ici."        # « M. », « Dr. » et « (p. 1) » ne coupent pas
    court = "Une phrase. Deux phrases."
    assert engine.tidy_text(court) == court
    assert engine.tidy_text(engine.tidy_text("Une. Deux. Trois. Quatre. Cinq.")) == "Une. Deux.\n\nTrois. Quatre. Cinq."   # stable
    # titres d'un exposé avec un plan : gardés seuls sur leur ligne, au-dessus de leur paragraphe (constaté le 20/12/2026 : collés au texte)
    plan = "Introduction\nUne. Deux.\n\nLe conquérant\nAlpha. Beta. Gamma. Delta. Epsilon.\n\nConclusion\nFin."
    attendu = "Introduction\nUne. Deux.\n\nLe conquérant\nAlpha. Beta.\n\nGamma. Delta. Epsilon.\n\nConclusion\nFin."
    assert engine.tidy_text(plan) == attendu and engine.tidy_text(attendu) == attendu
    assert engine.tidy_text("Voici le résumé :\nUne. Deux. Trois. Quatre.") == "Voici le résumé : Une. Deux.\n\nTrois. Quatre."   # « : » n'est pas un titre
    assert engine.tidy_text("Titre\n- un\n- deux") == "Titre\n- un\n- deux"                                              # liste intacte


# --- Sécurité des liens lus ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://192.168.1.2", "ftp://a.fr", "http://169.254.169.254/", "http://localhost:8080/"])
def test_adresses_non_publiques_refusees(engine, url):
    with pytest.raises(engine.PageError):
        engine.check_public_url(url)
