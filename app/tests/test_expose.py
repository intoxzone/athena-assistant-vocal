"""Exposé d'après tout l'article Wikipédia : plan demandé, lecture complète sur demande, rédaction partie par partie avec des titres
écrits par le code (faux Wikipédia et faux modèle, rien de réel)."""
import pages


CHARLEMAGNE = ("Rédige un exposé sur Charlemagne avec une introduction, trois parties (le conquérant, l'empereur, le réformateur) "
               "et une conclusion. Fais des paragraphes rédigés.")


def test_plan_avec_intitules():
    p = pages.parse_plan(CHARLEMAGNE)
    assert p == {"intro": True, "parts": ["Le conquérant", "L'empereur", "Le réformateur"], "conclusion": True, "count": 3}


def test_plan_sans_intitules_et_sans_plan():
    assert pages.parse_plan("exposé sur Mars en deux parties")["count"] == 2
    assert pages.parse_plan("exposé sur Mars en deux parties")["parts"] == []
    assert pages.parse_plan("fais un exposé sur Mars") is None


def test_lecture_complete_seulement_sur_demande():
    for oui in (CHARLEMAGNE, "exposé de 50 lignes sur Mars", "exposé détaillé sur Mars", "fais-moi un exposé complet sur Mars"):
        assert pages.wants_full_read(oui), oui
    for non in ("fais un exposé sur Mars", "exposé de 10 lignes sur Mars", "parle-moi de Mars en 100 mots"):
        assert not pages.wants_full_read(non), non


def test_annexes_retirees():
    t = pages._drop_annexes("Intro.\n\n== Vie ==\nTexte.\n\n=== Jeunesse ===\nSuite.\n\n== Notes et références ==\nx\n\n== Voir aussi ==\ny")
    assert "Texte." in t and "Suite." in t and "Notes et r" not in t and "Voir aussi" not in t and "\nx" not in t


def _moteur(engine, monkeypatch, article, demandes):
    """Moteur avec un faux Wikipédia et un faux modèle qui note chaque demande reçue."""
    monkeypatch.setattr(engine, "wiki_article", lambda subject, strict=False, full=False: dict(article, full=full))
    m = engine.AssistantEngine({})
    m._log = lambda t: None
    m.running = True

    def faux_modele(messages, tools=None, hold=False, speak=True):
        user = messages[-1]["content"]
        demandes.append(user)
        if "Prends des notes" in user: return "Note : Charlemagne, roi des Francs, couronné empereur en 800.", []
        if "Condense" in user: return "Notes condensées.", []
        if "UNIQUEMENT l'introduction" in user: return "Introduction\n\nCharlemagne domine l'Occident.", []
        if "UNIQUEMENT la conclusion" in user: return "Il meurt en 814.", []
        if "UNIQUEMENT la partie" in user:
            titre = user.split("UNIQUEMENT la partie « ")[1].split(" »")[0]
            return f"**{titre}**\nTexte sur {titre.lower()}.", []
        return "Exposé d'un seul bloc.", []
    m._stream_chat = faux_modele
    return m


def test_expose_complet_partie_par_partie(engine, monkeypatch):
    long_texte = "\n\n".join(f"Paragraphe {i}. " + "Charlemagne règne. " * 60 for i in range(40))      # bien plus que max_caracteres
    art = {"title": "Charlemagne", "url": "https://fr.wikipedia.org/wiki/Charlemagne", "text": long_texte, "truncated": False}
    demandes = []
    m = _moteur(engine, monkeypatch, art, demandes)
    doc = m._documentary_request(CHARLEMAGNE)
    assert doc and doc["full"]
    out = m._documentary(CHARLEMAGNE, doc)
    blocs = out.split("\n\n")
    assert [b.split("\n")[0] for b in blocs] == ["Introduction", "Le conquérant", "L'empereur", "Le réformateur", "Conclusion"]
    assert "**" not in out and out.count("Introduction") == 1          # titre répété par le modèle retiré, gras retiré
    notes = [d for d in demandes if "Prends des notes" in d]
    assert len(notes) >= 2                                              # l'article entier est lu par morceaux
    assert all(len(d) < engine.PDF_CHUNK_CHARS + 1500 for d in notes)
    assert m._doc["notes"]                                              # notes gardées pour « développe »
    assert m._sources[0]["via"] == "Wikipédia"
    # « développe » juste après : les notes servent à nouveau, l'article n'est pas relu
    avant = len([d for d in demandes if "Prends des notes" in d])
    m._documentary("développe", {"subject": "Charlemagne", "strict": False, "followup": True, "full": True})
    assert len([d for d in demandes if "Prends des notes" in d]) == avant


def test_expose_court_sans_lecture_complete(engine, monkeypatch):
    art = {"title": "Mars", "url": "https://fr.wikipedia.org/wiki/Mars", "text": "Mars est une planète. " * 20, "truncated": True}
    demandes = []
    m = _moteur(engine, monkeypatch, art, demandes)
    doc = m._documentary_request("fais un exposé sur Mars")
    assert doc and not doc["full"]
    assert m._documentary("fais un exposé sur Mars", doc) == "Exposé d'un seul bloc."
    assert len(demandes) == 1 and "Prends des notes" not in demandes[0]


def test_expose_arrete_par_stop(engine, monkeypatch):
    art = {"title": "Charlemagne", "url": "https://fr.wikipedia.org/wiki/C", "text": "\n\n".join("Texte. " * 300 for _ in range(10)),
           "truncated": False}
    demandes = []
    m = _moteur(engine, monkeypatch, art, demandes)
    m._abort.set()
    assert m._documentary(CHARLEMAGNE, m._documentary_request(CHARLEMAGNE)) == "Exposé interrompu."
    assert demandes == []


def test_decoupage_entre_paragraphes(engine):
    texte = "\n\n".join(["A" * 300, "B" * 300, "C" * 300, "D. " * 500])
    morceaux = engine.AssistantEngine._split_article(texte, 700)
    assert all(len(c) <= 700 for c in morceaux)
    assert morceaux[0] == "A" * 300 + "\n\n" + "B" * 300
    assert "".join(morceaux).replace("\n", "").replace(" ", "") == texte.replace("\n", "").replace(" ", "")


def test_adjectif_apres_expose(engine):
    """« un exposé complet sur Antoine Dupont » : « complet » n'est pas le sujet (constaté le 20/12/2026 : réponse de mémoire)."""
    m = engine.AssistantEngine({})
    m._log = lambda t: None
    cas = {"Écris moi un exposé complet sur Antoine Dupont.": ("Antoine Dupont", True),
           "Écris moi un éxposé complet sur Antoine Dupont.": ("Antoine Dupont", True),
           "Rédige un exposé très détaillé et structuré sur la guerre de Cent Ans": ("la guerre de Cent Ans", True),
           "une biographie complète de Napoléon": ("Napoléon", True),
           "exposé court sur Vénus": ("Vénus", False),
           "fais un petit exposé sur Mars": ("Mars", False),
           "fais un exposé sur Simple Minds": ("Simple Minds", False)}
    for phrase, (sujet, complet) in cas.items():
        d = m._documentary_request(phrase)
        assert d and d["subject"] == sujet and d["full"] == complet, (phrase, d)


# ------------------------------------------------------------------ plan automatique et fiche Wikidata
SECTIONS_DUPONT = [
    {"title": "Biographie", "size": 25800, "children": [{"title": "Origines", "size": 760}, {"title": "Débuts à Castres", "size": 1720},
                                                         {"title": "Affirmation en Top 14", "size": 2380}, {"title": "Éclosion au Stade toulousain", "size": 4950},
                                                         {"title": "L'un des meilleurs joueurs du monde", "size": 15700}]},
    {"title": "Vie privée", "size": 130, "children": []}, {"title": "Palmarès", "size": 2300, "children": []}]


def test_plan_automatique():
    assert pages.auto_plan(SECTIONS_DUPONT) == ["Affirmation en Top 14", "Éclosion au Stade toulousain", "L'un des meilleurs joueurs du monde", "Palmarès"]
    assert pages.auto_plan(SECTIONS_DUPONT, count=2) == ["Éclosion au Stade toulousain", "L'un des meilleurs joueurs du monde"]
    assert pages.auto_plan([{"title": "Seule", "size": 9000, "children": []}]) == []
    assert pages.auto_plan(None) == [] and pages.auto_plan([{"x": 1}]) == []


def test_sections_lues_seulement():
    ext = "Intro.\n\n== A ==\n" + "a" * 3000 + "\n\n== B ==\n=== B1 ===\n" + "b" * 2000 + "\n=== B2 ===\n" + "c" * 2000 + "\n\n== C ==\n" + "d" * 4000
    s = pages._sections(ext, 6000)
    assert [x["title"] for x in s] == ["A", "B"]                     # C commence après les 6 000 caractères lus
    assert [c["title"] for c in s[1]["children"]] == ["B1", "B2"]


class _RepWD:
    def __init__(self, data, status=200): self._d, self.status_code = data, status
    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.exceptions.HTTPError(str(self.status_code))
    def json(self): return self._d


def _stmt(value, rank="normal", qualifiers=None):
    return {"rank": rank, "mainsnak": {"snaktype": "value", "datavalue": {"value": value}}, "qualifiers": qualifiers or {}}


def _faux_wikidata(monkeypatch, appels):
    claims = {"P31": [_stmt({"id": "Q5"})],
              "P569": [_stmt({"time": "+0748-04-02T00:00:00Z", "precision": 11}, "preferred"), _stmt({"time": "+0742-00-00T00:00:00Z", "precision": 9})],
              "P19": [_stmt({"id": "Q2"}), _stmt({"id": "Q99"}, "deprecated")],
              "P570": [_stmt({"time": "+0814-01-28T00:00:00Z", "precision": 11})], "P20": [_stmt({"id": "Q3"})],
              "P22": [_stmt({"id": "Q4"})],
              "P39": [_stmt({"id": "Q6"}, qualifiers={"P580": [{"datavalue": {"value": {"time": "+0768-00-00T00:00:00Z"}}}],
                                                       "P582": [{"datavalue": {"value": {"time": "+0814-00-00T00:00:00Z"}}}]})],
              "P2048": [_stmt({"amount": "+1.84", "unit": "http://www.wikidata.org/entity/Q11573"})],
              "P571": [_stmt({"time": "-4540000000-00-00T00:00:00Z", "precision": 3})]}
    labels = {"Q2": "royaume des Francs", "Q3": "Aix-la-Chapelle", "Q4": "Pépin le Bref", "Q6": "roi des Francs", "Q11573": "mètre", "Q99": "faux lieu"}

    def get(url, params=None, headers=None, timeout=None):
        appels.append((url, dict(params)))
        assert url == "https://www.wikidata.org/w/api.php" and "AthenaAssistant" in headers["User-Agent"]
        if params["props"].startswith("claims"):
            return _RepWD({"entities": {"Q3044": {"claims": claims, "descriptions": {"fr": {"value": "empereur d'Occident"}}}}})
        return _RepWD({"entities": {q: {"labels": {"fr": {"value": labels[q]}}} for q in params["ids"].split("|") if q in labels}})
    monkeypatch.setattr(pages.requests, "get", get)


def test_fiche_wikidata(monkeypatch):
    appels = []
    _faux_wikidata(monkeypatch, appels)
    f = pages.wikidata_facts("Q3044")
    assert f[0] == "Description : empereur d'Occident"
    assert "Naissance : 2 avril 748 à royaume des Francs" in f            # valeur préférée seulement, lieu déprécié ignoré
    assert "Mort : 28 janvier 814 à Aix-la-Chapelle" in f
    assert "Père : Pépin le Bref" in f and "Fonctions : roi des Francs (768–814)" in f and "Taille : 1,84 mètre" in f
    assert not any(x.startswith("Nature") or x.startswith("Création") for x in f)     # « être humain » et âge géologique écartés
    assert len(appels) == 2
    assert pages.wikidata_facts("pas un identifiant") == [] and len(appels) == 2


def test_expose_avec_plan_automatique_et_fiche(engine, monkeypatch):
    appels = []
    _faux_wikidata(monkeypatch, appels)
    long_texte = "\n\n".join("Charlemagne règne. " * 60 for _ in range(40))
    art = {"title": "Charlemagne", "url": "https://fr.wikipedia.org/wiki/Charlemagne", "text": long_texte, "truncated": False,
           "qid": "Q3044", "sections": SECTIONS_DUPONT}
    demandes = []
    m = _moteur(engine, monkeypatch, art, demandes)
    out = m._documentary("Écris moi un exposé complet sur Charlemagne", m._documentary_request("Écris moi un exposé complet sur Charlemagne"))
    titres = [b.split("\n")[0] for b in out.split("\n\n")]
    assert titres == ["Introduction", "Affirmation en Top 14", "Éclosion au Stade toulousain", "L'un des meilleurs joueurs du monde", "Palmarès", "Conclusion"]
    redaction = [d for d in demandes if "UNIQUEMENT" in d]
    assert redaction and all("Fiche Wikidata" in d and "Mort : 28 janvier 814" in d for d in redaction)
    assert [s["via"] for s in m._sources] == ["Wikipédia", "Wikidata"]
    assert m._sources[1]["url"] == "https://www.wikidata.org/wiki/Q3044"


def test_expose_wikidata_en_panne(engine, monkeypatch):
    def panne(*a, **k):
        import requests
        raise requests.exceptions.ConnectionError("injoignable")
    monkeypatch.setattr(pages.requests, "get", panne)
    monkeypatch.setattr(engine, "wikidata_facts", pages.wikidata_facts)
    art = {"title": "Mars", "url": "https://fr.wikipedia.org/wiki/Mars", "text": "Mars est une planète. " * 20, "truncated": True, "qid": "Q111"}
    demandes = []
    m = _moteur(engine, monkeypatch, art, demandes)
    assert m._documentary("fais un exposé sur Mars", m._documentary_request("fais un exposé sur Mars")) == "Exposé d'un seul bloc."
    assert "Fiche Wikidata" not in demandes[0] and [s["via"] for s in m._sources] == ["Wikipédia"]


def test_fiche_desactivee(engine, monkeypatch):
    import config
    monkeypatch.setattr(engine, "DOC_WIKIDATA", False)
    appels = []
    _faux_wikidata(monkeypatch, appels)
    art = {"title": "Mars", "url": "https://fr.wikipedia.org/wiki/Mars", "text": "Mars est une planète. " * 20, "truncated": True, "qid": "Q111"}
    m = _moteur(engine, monkeypatch, art, [])
    m._documentary("fais un exposé sur Mars", m._documentary_request("fais un exposé sur Mars"))
    assert appels == []


def test_notes_rangees_et_parties_deja_ecrites(engine, monkeypatch):
    """Chaque partie ne reçoit que ses notes et voit les parties déjà écrites (constaté le 20/12/2026 : doublons, dates contradictoires)."""
    long_texte = "\n\n".join("Charlemagne règne. " * 60 for _ in range(40))
    art = {"title": "Charlemagne", "url": "https://fr.wikipedia.org/wiki/Charlemagne", "text": long_texte, "truncated": False}
    demandes = []
    m = _moteur(engine, monkeypatch, art, demandes)
    redaction = []

    def faux_modele(messages, tools=None, hold=False, speak=True):
        user = messages[-1]["content"]
        demandes.append(user)
        if "Prends des notes" in user:
            assert "[1] Le conquérant" in user and "[3] Le réformateur" in user
            return ("[0] Fils de Pépin le Bref.\n- [1] Conquête de la Lombardie en 774.\n[2] Couronné le 25 décembre 800.\n"
                    "[3] Missi dominici.\nfait sans numéro\n[9] numéro inconnu"), []
        redaction.append(user)
        return "Texte de la partie " + str(len(redaction)) + ".", []
    m._stream_chat = faux_modele
    out = m._documentary(CHARLEMAGNE, m._documentary_request(CHARLEMAGNE))
    assert [b.split("\n")[0] for b in out.split("\n\n")] == ["Introduction", "Le conquérant", "L'empereur", "Le réformateur", "Conclusion"]
    intro, conq, emp, ref, concl = redaction
    assert "Fils de Pépin" in intro and "fait sans numéro" in intro and "numéro inconnu" in intro and "774" not in intro
    assert "774" in conq and "800" not in conq and "Missi" not in conq
    assert "25 décembre 800" in emp and "774" not in emp.split("DÉJÀ ÉCRITES")[0]
    assert "Missi dominici" in ref
    assert "DÉJÀ ÉCRITES" not in intro                                   # rien d'écrit avant l'introduction
    assert "Introduction\nTexte de la partie 1." in conq                 # la partie suivante voit ce qui précède
    assert "Le réformateur\nTexte de la partie 4." in concl and "« ainsi »" in concl
    notes = m._doc["notes"]
    assert notes[1].count("774") == 1 and set(notes) == {0, 1, 2, 3}


def test_parties_deja_ecrites_coupees(engine):
    blocs = [f"Partie {k}\n" + ("Phrase. " * 150) for k in range(6)]
    prev = engine.AssistantEngine._previous_text(blocs, 3000)
    assert len(prev) <= 3010 and prev.startswith("[…]") and blocs[-1] in prev
