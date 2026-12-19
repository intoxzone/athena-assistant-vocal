"""Qui répond à une phrase ? Athena choisit l'outil par le CODE (pas par le modèle) : mails, offres d'emploi, « stop »,
agenda, météo, calculs, News IA, documents, lecture des sources. Une phrase mal classée part chez le mauvais outil,
ou chez le modèle qui peut alors inventer (« j'ai supprimé ton rappel » alors que rien n'a été fait)."""
import datetime

import pytest

import agenda
import calcul
import documents
import emploi
import meteo
import veille


# --- Mails ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("texte, attendu", [
    ("résume mes mails", True),
    ("j'ai des nouveaux mails ?", True),
    ("envoie un mail à Paul", False),          # écrire : Athena ne sait pas, et ne doit pas faire semblant
    ("mail", False),
])
def test_mails(engine, texte, attendu):
    assert engine.is_mail_request(texte) is attendu


def test_nombre_de_mails_dit_a_voix_haute(engine):
    assert engine.spoken_mail_count(5, 5) == "Tu as 5 nouveaux mails. J'écris le résumé à l'écran."
    assert engine.spoken_mail_count(0, 0) == "Tu n'as aucun nouveau mail."
    assert engine.spoken_mail_count(23, 15) == "Tu as 23 nouveaux mails. J'écris à l'écran le résumé des 15 plus récents."


# --- « stop » ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("texte, attendu", [
    ("stop", True),
    ("ça suffit", True),
    ("tais-toi", True),
    ("stop la musique demain soir avec moi", False),     # phrase longue : une vraie demande, pas un « stop »
])
def test_stop(engine, texte, attendu):
    assert engine.is_stop_command(engine.normalize_text(texte)) is attendu


# --- Offres d'emploi -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("texte, attendu", [
    ("cherche des offres d'emploi de cariste", True),
    ("cherche un job", True),
    ("je veux du travail", True),
    ("y a-t-il des annonces d'emploi à Lyon ?", True),
    ("quel est le meilleur job du monde", False),
    ("le droit du travail", False),
    ("mon emploi du temps", False),
])
def test_offres_emploi(engine, texte, attendu):
    assert engine.is_job_request(texte) is attendu


def test_offres_emploi_exemple_du_readme(engine):
    # Exemple donné dans le README et config.exemple.toml.
    assert engine.is_job_request("cherche des offres d'emploi de cariste")
    # Limite connue, voulue : sans mot emploi/job/boulot/travail/poste, ce n'est pas une offre
    # (évite « cherche des offres de forfait mobile »).
    assert not engine.is_job_request("cherche des offres de cariste")


def test_offres_emploi_decoupage(engine, monkeypatch):
    monkeypatch.setattr(emploi, "_lookup_commune", lambda nom: ("69123", "Lyon") if nom.lower() == "lyon" else None)
    assert engine.parse_job_request("cherche des offres de cariste") == ("cariste", None, None, None)
    assert engine.parse_job_request("annonces de boulot à Lyon en CDI") == ("", "CDI", ("69123", "Lyon"), None)
    assert engine.parse_job_request("cherche un job") == ("", None, None, None)


# --- Lecture automatique des sources -------------------------------------------------------------------------------
@pytest.mark.parametrize("texte, attendu", [
    ("résume tout", 3),
    ("lis les 2 premiers articles", 2),
    ("fais un résumé des sources", 3),
    ("résume", None),
    ("lis l'article", None),
    ("résume mes mails", None),
])
def test_lecture_des_sources(engine, texte, attendu):
    assert engine.sources_read_request(texte, 3) == attendu


# --- Agenda --------------------------------------------------------------------------------------------------------
def test_agenda():
    jour = datetime.date(2026, 12, 11)
    demain = agenda.parse_agenda_request("j'ai quoi de prévu demain ?", jour)
    assert (demain["first"], demain["last"], demain["kind"]) == (datetime.date(2026, 12, 12), datetime.date(2026, 12, 12), "day")
    semaine = agenda.parse_agenda_request("mon agenda cette semaine", jour)
    assert (semaine["first"], semaine["last"]) == (datetime.date(2026, 12, 11), datetime.date(2026, 12, 13))
    assert agenda.parse_agenda_request("ajoute un rendez-vous demain", jour) is None      # écrire : jamais
    assert agenda.parse_agenda_request("j'ai prévu de partir", jour) is None


# --- Météo ---------------------------------------------------------------------------------------------------------
def test_meteo():
    assert meteo.parse_weather_request("quel temps demain à Lyon ?")["places"] == ["Lyon"]
    assert meteo.parse_weather_request("quel temps demain à Lyon ?")["when"] == "tomorrow"
    pluie = meteo.parse_weather_request("va-t-il pleuvoir ce week-end ?")
    assert (pluie["when"], pluie["focus"]) == ("weekend", "rain")
    assert meteo.parse_weather_request("la météo au Havre")["places"][0] == "Le Havre"
    assert meteo.parse_weather_request("la température de mon PC") is None
    assert meteo.parse_weather_request("100 degrés en celsius") is None              # c'est une conversion


# --- Calculs -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("texte, debut", [
    ("combien font 17 % de 240 ?", "17 % de 240 = 40,8."),
    ("5 miles en km", "5 miles = 8,0467 kilomètres."),
    ("calcule 2 puissance 10", "2 ^ 10 = 1 024"),
    ("100 degrés celsius en fahrenheit", "100 degrés Celsius = 212 degrés Fahrenheit."),
])
def test_calculs(texte, debut):
    assert calcul.parse_calc_request(texte)["text"].startswith(debut)


def test_devises_sans_reseau(monkeypatch):
    monkeypatch.setattr(calcul, "fetch_rate", lambda montant, de, vers: (montant * 0.5, "2026-12-18"))
    rep = calcul.parse_calc_request("80 dollars en euros")
    assert rep is not None and "40" in rep["text"]


def test_pas_un_calcul():
    assert calcul.parse_calc_request("combien fait la tour Eiffel") is None
    with pytest.raises(calcul.CalcError):
        calcul.parse_calc_request("combien font 1 / 0")


def test_calculateur_sur():
    assert calcul.safe_eval("2**10") == 1024
    for piege in ("__import__('os')", "10**10**10", "1/0", "open('x')"):
        with pytest.raises(calcul.CalcError):
            calcul.safe_eval(piege)


# --- News IA -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("texte, attendu", [
    ("donne-moi les news IA", True),
    ("quoi de neuf côté modèles d'IA ?", True),
    ("mets-toi en veille", False),
    ("les news du foot", False),
])
def test_news_ia(texte, attendu):
    assert veille.is_veille_request(texte) is attendu


# --- Documents -----------------------------------------------------------------------------------------------------
def test_documents_pages():
    assert documents.parse_pages("résume la page 3", 5) == (3, 3)
    assert documents.parse_pages("pages 2 à 4", 5) == (2, 4)
    assert documents.parse_pages("la dernière page", 5) == (5, 5)
    assert documents.parse_pages("les 3 premières pages", 5) == (1, 3)
    assert documents.parse_pages("résume la feuille 2", 3, "feuille", "feuilles") == (2, 2)
    with pytest.raises(documents.DocError):
        documents.parse_pages("page 9", 5)


def test_documents_demandes():
    assert documents.is_close_request("ferme le PDF") and documents.is_close_request("ferme le document")
    assert not documents.is_close_request("ferme la porte")
    assert documents.is_summary("de quoi ça parle") and not documents.is_summary("quel est le budget")


def test_chemin_colle(tmp_path):
    f = tmp_path / "notes.txt"
    f.write_text("bonjour", encoding="utf-8")
    assert documents.document_path_from_text(f'"{f}"') == str(f)
    assert documents.document_path_from_text(str(f)) == str(f)
    assert documents.document_path_from_text(str(f) + " résume-le") is None          # du texte en plus : message normal
    assert documents.document_path_from_text(str(tmp_path / "absent.txt")) is None
