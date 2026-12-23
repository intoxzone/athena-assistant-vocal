"""Routines (routines.py, et le choix de la routine par le moteur) et nettoyage du rapport de Diagnostic.bat."""
import json
import os

import pytest

import routines


def routine(nom, phrases, parties=None):
    return {"nom": nom, "phrases": phrases,
            "parties": parties if parties is not None else [{"type": "meteo", "ville": ""}]}


MATIN = routine("Routine du matin", ["routine du matin", "lance la routine"])
SOIR = routine("Routine du soir", ["routine du soir", "bonne nuit"],
               [{"type": "message", "titre": "", "texte": "Dors bien."}, {"type": "rappels", "jour": "demain"}])


def test_trouver_la_routine():
    assert routines.find([MATIN, SOIR], "routine du soir")["nom"] == "Routine du soir"
    assert routines.find([MATIN, SOIR], "Athena, lance la routine s'il te plaît")["nom"] == "Routine du matin"
    assert routines.find([MATIN, SOIR], "parle-moi de ta routine") is None
    longue = "routine du matin " + "et encore beaucoup de mots dans cette phrase vraiment très longue"
    assert routines.find([MATIN], longue) is None           # une phrase noyée dans un long message ne déclenche rien


def test_verification():
    propres, erreurs = routines.check([MATIN, SOIR])
    assert erreurs == [] and len(propres) == 2
    _, erreurs = routines.check([MATIN, routine("Autre", ["routine du matin"])])
    assert erreurs, "deux routines ne peuvent pas avoir la même phrase"
    _, erreurs = routines.check([routine("", ["routine x"])])
    assert erreurs, "une routine doit avoir un nom"
    _, erreurs = routines.check([routine("Courte", ["salut"])])
    assert erreurs, "une phrase d'un seul mot est refusée"
    _, erreurs = routines.check([routine(f"R{i}", [f"routine numero {i}"]) for i in range(7)])
    assert erreurs, "6 routines au maximum"


def test_enregistrer_et_relire(tmp_path):
    chemin = str(tmp_path / "routines.json")
    assert routines.load(chemin) is None                     # rien encore : le moteur écrira la routine d'exemple
    assert routines.save([MATIN, SOIR], chemin) == []
    assert [r["nom"] for r in routines.load(chemin)] == ["Routine du matin", "Routine du soir"]
    assert routines.save([], chemin) == []                    # on peut tout supprimer (19/12/2026)
    assert routines.load(chemin) == []


def test_fichier_abime(tmp_path):
    chemin = tmp_path / "routines.json"
    chemin.write_text("[ pas du json", encoding="utf-8")
    assert routines.load(str(chemin)) is None
    assert (tmp_path / "routines.json.bad").exists()


def test_phrases_de_debut_et_de_fin():
    assert routines.opening("Routine du soir") == "C'est parti pour ta routine du soir."
    assert routines.closing("Routine du soir") == "Voilà pour ce soir."
    assert routines.closing("Routine du matin") == "Voilà pour ce matin."


def test_exemples_selon_le_sujet():
    titre, recherche, sites = routines.actu_examples("Cinéma", "")
    assert sites == "allocine.fr, premiere.fr, ecranlarge.com"
    assert routines.actu_examples("", "", 0)[0] != routines.actu_examples("", "", 1)[0]    # un thème différent par rang


def test_moteur_routine_par_defaut_puis_fichier(engine):
    """Sans routines.json : la routine du matin vient de config.toml. Avec un fichier vide : plus aucune routine."""
    assert engine.is_routine_request("routine du matin") is not None
    assert routines.save([], routines.PATH) == []
    assert engine.is_routine_request("routine du matin") is None
    assert routines.save([SOIR], routines.PATH) == []
    assert engine.is_routine_request("bonne nuit")["nom"] == "Routine du soir"


# --- Diagnostic : rien de personnel dans le rapport ----------------------------------------------------------------
@pytest.fixture
def diagnostic(monkeypatch):
    import diagnostic as d
    monkeypatch.setattr(d, "_secrets_connus", set())
    return d


def test_rapport_sans_donnees_personnelles(diagnostic, monkeypatch):
    monkeypatch.setenv("USERNAME", "jeanmichel")
    monkeypatch.setenv("COMPUTERNAME", "PC-DE-JEAN")
    monkeypatch.setenv("USERPROFILE", r"C:\Users\jeanmichel")
    diagnostic._secrets_connus.update({"recherche.mondomaine.fr", "imap.mondomaine.fr"})
    texte = ("erreur sur https://recherche.mondomaine.fr/search pour jean@mondomaine.fr depuis C:\\Users\\jeanmichel\\Documents "
             "et C:\\Users\\autre\\x, serveur imap.mondomaine.fr, PC-DE-JEAN, session jeanmichel")
    propre = diagnostic.masquer(texte)
    for fuite in ("mondomaine", "jean@", "jeanmichel", "autre", "PC-DE-JEAN"):
        assert fuite not in propre, fuite


def test_rapport_lit_les_valeurs_de_config_sans_le_moteur(diagnostic, monkeypatch, tmp_path):
    (tmp_path / "config.toml").write_text(
        '[recherche]\nurl = "https://recherche.secret.fr"\nutilisateur = "pseudo"\n'
        '[mails.comptes.1]\nnom = "Perso"\nserveur = "imap.secret.fr"\nutilisateur = "moi@secret.fr"\nmot_de_passe_env = "X"\n', encoding="utf-8")
    monkeypatch.setattr(diagnostic, "HERE", str(tmp_path))
    diagnostic.secrets_de_la_config()
    propre = diagnostic.masquer("recherche.secret.fr imap.secret.fr pseudo moi@secret.fr")
    assert "secret" not in propre and "pseudo" not in propre


def test_diagnostic_base_sans_contenu_ni_ecriture(diagnostic, monkeypatch, tmp_path):
    """La section « Données d'Athena » donne des nombres, jamais de contenu, et n'écrit rien dans la base."""
    import db, history
    s = history.HistoryStore(str(tmp_path / "h.json"))
    cid = s.add_turn(None, "résume mes mails", "Facture EDF de 84,20 €", private=True, keep_private=True)
    s.add_turn(cid, "et demain ?", "Pluie à Lyon.")
    db.close()
    monkeypatch.setattr(diagnostic, "HERE", os.path.dirname(db.DB_PATH))
    monkeypatch.setattr(diagnostic, "DB_FILE", db.DB_PATH)
    avant = os.path.getmtime(db.DB_PATH), sorted(os.listdir(os.path.dirname(db.DB_PATH)))
    r = diagnostic.Rapport()
    diagnostic.verifier_base(r)
    lignes = [t for _, ls in r.sections for _, t, _ in ls]
    assert any("Discussions : 1 (2 échanges, dont 1 privés chiffrés)" in t for t in lignes), lignes
    assert not any(x in " ".join(lignes) for x in ("EDF", "Lyon", "mails"))
    assert (os.path.getmtime(db.DB_PATH), sorted(os.listdir(os.path.dirname(db.DB_PATH)))) == avant    # rien écrit, aucun fichier créé


def test_diagnostic_base_absente(diagnostic, monkeypatch, tmp_path):
    (tmp_path / "prefs.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(diagnostic, "HERE", str(tmp_path))
    monkeypatch.setattr(diagnostic, "DB_FILE", str(tmp_path / "athena.db"))
    r = diagnostic.Rapport()
    diagnostic.verifier_base(r)
    lignes = " ".join(t for _, ls in r.sections for _, t, _ in ls)
    assert "pas encore créée" in lignes and "prefs.json" in lignes and not (tmp_path / "athena.db").exists()
