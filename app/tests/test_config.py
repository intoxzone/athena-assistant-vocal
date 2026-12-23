"""Lecture de config.toml (config.py) : valeurs appliquées, erreurs signalées sans planter.

Chaque test charge une copie NEUVE de config.py avec un faux config.toml (dossier temporaire) :
le vrai config.toml n'est jamais lu, et les réglages du reste des tests ne bougent pas.
"""
import importlib.util
import os

import pytest

import agenda
import veille

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_VEILLE = ("ACTIVE", "CHECK_AT_START", "DAYS", "ARTICLE_DAYS", "SIZE_OK_GB", "SIZE_LIMIT_GB", "MAX_MODELS", "MAX_ARTICLES",
           "TIMEOUT", "HIDE_TOO_BIG", "PUBLISHERS", "ARTICLE_SOURCES", "QWEN_MIN", "QWEN_MAX_PARAMS")


@pytest.fixture
def charger(tmp_path, monkeypatch, capsys):
    """charger(texte ou octets) → (copie de config.py, lignes affichées)."""
    # config.py règle aussi agenda.py et veille.py : on remet leurs valeurs à la fin du test
    for nom in _VEILLE: monkeypatch.setattr(veille, nom, getattr(veille, nom))
    monkeypatch.setattr(agenda, "TIMEOUT", agenda.TIMEOUT)
    monkeypatch.setattr(agenda, "MAX_EVENTS", agenda.MAX_EVENTS)

    def _charger(contenu):
        fichier = tmp_path / "config.toml"
        if contenu is not None:
            fichier.write_bytes(contenu if isinstance(contenu, bytes) else contenu.encode("utf-8"))
        monkeypatch.setenv("ATHENA_CONFIG", str(fichier))
        spec = importlib.util.spec_from_file_location("config_essai", os.path.join(APP, "config.py"))
        mod = importlib.util.module_from_spec(spec)
        capsys.readouterr()
        spec.loader.exec_module(mod)
        return mod, capsys.readouterr().out.splitlines()
    return _charger


def test_sans_fichier(charger):
    cfg, lignes = charger(None)
    assert cfg.MODEL_NAME == "qwen3.5:9b" and cfg.SEARX_URL == ""
    assert lignes == ["[Config] config.toml absent : valeurs par défaut du code utilisées."]


def test_valeurs_appliquees(charger):
    cfg, lignes = charger('[llm]\nmodele = "qwen3.5:4b"\ntaille_contexte = 8192\n'
                          '[ecoute]\nmot_reveil = "  Athena "\n'
                          '[agenda]\ndelai = 20.0\n')
    assert cfg.MODEL_NAME == "qwen3.5:4b" and cfg.NUM_CTX == 8192
    assert cfg.WAKE_WORD == "athena"                       # mis en minuscules, espaces retirés
    assert agenda.TIMEOUT == 20.0                          # transmis à agenda.py
    assert lignes[-1] == "[Config] config.toml chargé (4 réglage(s) appliqué(s))."


def test_erreurs_signalees_sans_planter(charger):
    cfg, lignes = charger('[llm]\ntaille_contexte = 10\nmodele = 3\nmodel = "x"\n[inconnue]\na = 1\n')
    texte = "\n".join(lignes)
    assert cfg.NUM_CTX == 4096 and cfg.MODEL_NAME == "qwen3.5:9b"     # valeurs par défaut gardées
    assert "taille_contexte = 10 : la valeur doit être comprise entre 512 et 131072" in texte
    assert "modele = 3 : du texte entre guillemets est attendu" in texte
    assert "[llm] clé inconnue ignorée : model" in texte
    assert "section inconnue ignorée : [inconnue]" in texte
    assert lignes[-1] == "[Config] config.toml chargé (0 réglage(s) appliqué(s))."


def test_fichier_casse_ou_avec_bom(charger):
    cfg, lignes = charger('[llm\nmodele = "x"')
    assert cfg.MODEL_NAME == "qwen3.5:9b" and "illisible" in lignes[0]
    cfg, lignes = charger(b'\xef\xbb\xbf[llm]\nmodele = "qwen3.5:4b"\n')      # BOM ajouté par PowerShell 5.1
    assert cfg.MODEL_NAME == "qwen3.5:9b" and "illisible" in lignes[0]


def test_boites_mail(charger):
    cfg, lignes = charger('[mails.comptes.1]\nnom = "Perso"\nserveur = "imap.exemple.fr"\nutilisateur = "moi"\nmot_de_passe_env = "MDP_1"\n'
                          '[mails.comptes.2]\nnom = "Incomplète"\nserveur = "imap.exemple.fr"\n'
                          '[mails.comptes.3]\nnom = "Mauvaise"\nserveur = "s"\nutilisateur = "u"\nmot_de_passe_env = "pas valide !"\n')
    assert list(cfg.MAIL_ACCOUNTS) == ["1"]
    assert cfg.MAIL_ACCOUNTS["1"]["port"] == 993 and cfg.MAIL_ACCOUNTS["1"]["securite"] == "ssl"
    texte = "\n".join(lignes)
    assert "[mails.comptes.2] incomplet" in texte and "[mails.comptes.3] securite doit valoir" in texte


def test_listes_et_seuils(charger):
    cfg, lignes = charger('[routine]\nparties = ["Météo", "inconnu", "mails"]\nphrases = ["Routine du MATIN !"]\n'
                          'recherche_monde = "x"\n[ecoute]\nseuil_parole = 0.3\nseuil_silence = 0.4\n')
    assert not hasattr(cfg, "ROUTINE_PARTS") and not hasattr(cfg, "ROUTINE_PHRASES")   # routine du matin en dur retirée (23/12/2026)
    assert (cfg.VAD_SPEECH_PROB, cfg.VAD_SILENCE_PROB) == (0.5, 0.35)   # seuils incohérents : valeurs par défaut
    texte = "\n".join(lignes)
    assert "seuil_silence doit être inférieur" in texte
    assert "clé inconnue" not in texte                              # anciens réglages de la routine : ignorés sans message


def test_secret_lu_dans_l_environnement(monkeypatch):
    import config
    monkeypatch.setenv("ATHENA_ESSAI_SECRET", "abc")
    assert config.get_secret("ATHENA_ESSAI_SECRET") == "abc"
