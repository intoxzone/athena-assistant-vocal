"""Coffre des clés (cles.py), services de l'onglet « Clés et services » (services.py), accès à l'agenda chiffré, boîtes mail dans config.toml.
Aucune vraie clé, aucun vrai service : faux essais, base et config.toml dans le dossier du test."""
import json
import os

import pytest

import agenda
import cles
import coffre
import config
import configurer
import db
import engine
import mails
import recherche
import services

FAUSSE = "tvly-FAUSSE-cle-de-test-8f2a"


@pytest.fixture
def chaine(monkeypatch, tmp_path):
    """La vraie recherche des clés (coffre d'Athena puis variables), et un config.toml du dossier du test."""
    monkeypatch.setattr(config, "get_secret", lambda n, d=None: cles.get(n, d))
    monkeypatch.setattr(engine, "get_secret", lambda n, d=None: cles.get(n, d))
    cfg = tmp_path / "config.toml"
    cfg.write_text('[recherche]\nfournisseur = "auto"\n', encoding="utf-8")
    monkeypatch.setattr(engine, "CONFIG_PATH", str(cfg))
    monkeypatch.setattr(config, "CONFIG_PATH", str(cfg))
    monkeypatch.setattr(config, "SEARCH_PROVIDER", "auto")
    monkeypatch.setattr(config, "MAIL_ACCOUNTS", config.MAIL_ACCOUNTS)
    saved = dict(config.MAIL_ACCOUNTS)
    config.MAIL_ACCOUNTS.clear()
    yield cfg
    config.MAIL_ACCOUNTS.clear(); config.MAIL_ACCOUNTS.update(saved)


def test_coffre_ecrit_chiffre_et_relit():
    cles.write("ATHENA_TAVILY_KEY", FAUSSE)
    assert cles.read("ATHENA_TAVILY_KEY") == FAUSSE
    with open(db.DB_PATH, "rb") as f: brut = f.read()
    for suffixe in ("-wal",):
        if os.path.exists(db.DB_PATH + suffixe):
            with open(db.DB_PATH + suffixe, "rb") as f: brut += f.read()
    assert b"FAUSSE" not in brut and FAUSSE.encode() not in brut       # jamais en clair dans le fichier
    assert cles.source("ATHENA_TAVILY_KEY") == "athena"
    assert cles.masked(FAUSSE) == "●●●● 8f2a" and cles.masked("court") == "●●●●" and cles.masked("") == ""
    cles.delete("ATHENA_TAVILY_KEY")
    assert cles.read("ATHENA_TAVILY_KEY") is None and cles.source("ATHENA_TAVILY_KEY") is None


def test_coffre_passe_avant_la_variable_de_windows(monkeypatch):
    monkeypatch.setenv("ATHENA_BRAVE_KEY", "ancienne-cle-setx-0000")
    assert cles.get("ATHENA_BRAVE_KEY") == "ancienne-cle-setx-0000" and cles.source("ATHENA_BRAVE_KEY") == "windows"
    cles.write("ATHENA_BRAVE_KEY", "nouvelle-cle-athena-1111")
    assert cles.get("ATHENA_BRAVE_KEY") == "nouvelle-cle-athena-1111"


def test_cle_chiffree_ailleurs_illisible_sans_erreur(monkeypatch, capsys):
    cles.write("ATHENA_JOOBLE_KEY", "cle-jooble-1234567890")
    cles.clear_cache()
    def refus(data): raise coffre.CoffreError("autre PC")
    monkeypatch.setattr(coffre, "unprotect", refus)
    assert cles.read("ATHENA_JOOBLE_KEY") is None
    assert cles.source("ATHENA_JOOBLE_KEY") == "illisible"
    sortie = capsys.readouterr().out
    assert "illisible" in sortie and "1234567890" not in sortie


def test_coffre_en_panne_rien_en_clair(monkeypatch):
    def refus(data): raise coffre.CoffreError("indisponible")
    monkeypatch.setattr(coffre, "protect", refus)
    with pytest.raises(coffre.CoffreError): cles.write("ATHENA_TAVILY_KEY", FAUSSE)
    assert cles.names() == []


def test_enregistrer_une_cle_apres_essai(chaine):
    appels = []
    def essai(sid, value): appels.append((sid, value)); return "ok", "clé acceptée (0 / 1000 crédits utilisés)"
    r = services.save_key("tavily", "  " + FAUSSE + "\n", tester=essai)
    assert r["saved"] and r["state"] == "ok" and appels == [("tavily", FAUSSE)]
    assert FAUSSE not in r["message"]
    assert config.get_secret("ATHENA_TAVILY_KEY") == FAUSSE
    assert services.key_status("tavily") == {"source": "athena", "masked": "●●●● 8f2a"}
    assert config.SEARCH_PROVIDER == "mixte" and 'fournisseur = "mixte"' in chaine.read_text(encoding="utf-8")


def test_cle_refusee_rien_enregistre(chaine):
    r = services.save_key("brave", "mauvaise-cle-123456", tester=lambda s, v: ("erreur", "clé refusée par Brave (422)"))
    assert not r["saved"] and r["state"] == "erreur" and "Rien n'a été enregistré" in r["message"]
    assert cles.names() == [] and config.SEARCH_PROVIDER == "auto"


def test_limite_atteinte_cle_gardee(chaine):
    r = services.save_key("jooble", "cle-jooble-abcdef123456", tester=lambda s, v: ("reserve", "limite du jour atteinte"))
    assert r["saved"] and r["state"] == "reserve" and "limite" in r["message"]


def test_nouvelle_cle_leve_la_pause(chaine):
    recherche._tavily["off_until"] = 9e18; recherche._tavily["error"] = "clé refusée"
    services.save_key("tavily", FAUSSE, tester=lambda s, v: ("ok", "clé acceptée"))
    assert recherche._tavily["off_until"] == 0.0 and recherche._tavily["error"] == ""


def test_supprimer_une_cle_retire_aussi_la_variable(chaine, monkeypatch):
    monkeypatch.setenv("ATHENA_TAVILY_KEY", "ancienne-setx-9999")
    services.save_key("tavily", FAUSSE, tester=lambda s, v: ("ok", "clé acceptée"))
    services.delete_key("tavily")
    assert config.get_secret("ATHENA_TAVILY_KEY") is None and "ATHENA_TAVILY_KEY" not in os.environ
    assert config.SEARCH_PROVIDER == "auto"


def test_searxng_enregistre_et_retire(chaine, monkeypatch):
    monkeypatch.setattr(config, "SEARX_URL", ""); monkeypatch.setattr(engine, "SEARX_URL", "")
    monkeypatch.setattr(config, "SEARX_USER", ""); monkeypatch.setattr(engine, "SEARX_USER", "")
    vus = []
    def essai(url, user, pwd, moteurs): vus.append((url, user, pwd)); return "ok", "20 résultat(s)"
    r = services.save_searx("recherche.exemple.fr", "moi", "mdp-secret-42", tester=essai)
    assert r["saved"] and vus == [("https://recherche.exemple.fr/search", "moi", "mdp-secret-42")]
    assert "mdp-secret-42" not in r["message"] and "mdp-secret-42" not in chaine.read_text(encoding="utf-8")
    assert config.SEARX_URL == engine.SEARX_URL == "https://recherche.exemple.fr/search"
    assert recherche.searx_configured()
    r = services.save_searx("recherche.exemple.fr", "moi", "", tester=essai)     # mot de passe vide = l'actuel
    assert r["saved"] and vus[-1][2] == "mdp-secret-42"
    services.remove_searx()
    assert config.SEARX_URL == "" and not recherche.searx_configured() and config.get_secret("ATHENA_SEARX_PASSWORD") is None


def test_searxng_refuse_rien_ecrit(chaine, monkeypatch):
    monkeypatch.setattr(config, "SEARX_URL", ""); monkeypatch.setattr(engine, "SEARX_URL", "")
    r = services.save_searx("https://x.fr", "moi", "mdp", tester=lambda *a: ("erreur", "utilisateur ou mot de passe refusé (401)"))
    assert not r["saved"] and config.SEARX_URL == "" and cles.names() == []
    assert services.save_searx("pas une adresse", "moi", "mdp")["state"] == "erreur"


def test_boite_mail_ajoutee_modifiee_retiree(chaine):
    vus = []
    def essai(acc, pwd): vus.append((dict(acc), pwd)); return 12
    champs = {"nom": "Gmail", "utilisateur": "moi@exemple.fr", "serveur": "imap.gmail.com", "port": 993, "securite": "ssl"}
    r = services.save_account(None, champs, "mdp-appli-1", tester=essai)
    assert r["saved"] and "12 mail" in r["message"]
    assert config.MAIL_ACCOUNTS["1"]["mot_de_passe_env"] == "ATHENA_MAIL_1_PASSWORD"
    texte = chaine.read_text(encoding="utf-8")
    assert "[mails.comptes.1]" in texte and "mdp-appli-1" not in texte
    assert config.get_secret("ATHENA_MAIL_1_PASSWORD") == "mdp-appli-1"
    r = services.save_account(None, {**champs, "nom": "Perso", "serveur": "ssl0.ovh.net"}, "mdp-2", tester=essai)
    assert r["saved"] and sorted(config.MAIL_ACCOUNTS) == ["1", "2"]
    r = services.save_account("1", {**champs, "nom": "Gmail pro"}, "", tester=essai)       # mot de passe gardé
    assert r["saved"] and vus[-1][1] == "mdp-appli-1" and config.MAIL_ACCOUNTS["1"]["nom"] == "Gmail pro"
    assert [a["nom"] for a in services.accounts()] == ["Gmail pro", "Perso"]
    services.delete_account("1")
    assert sorted(config.MAIL_ACCOUNTS) == ["2"] and "[mails.comptes.1]" not in chaine.read_text(encoding="utf-8")
    assert config.get_secret("ATHENA_MAIL_1_PASSWORD") is None


def test_boite_mail_refusee_ou_invalide(chaine):
    champs = {"nom": "Gmail", "utilisateur": "moi@exemple.fr", "serveur": "imap.gmail.com", "port": 993, "securite": "ssl"}
    def refus(acc, pwd): raise mails.MailError("connexion refusée : vérifie l'identifiant et le mot de passe")
    r = services.save_account(None, champs, "faux", tester=refus)
    assert not r["saved"] and not config.MAIL_ACCOUNTS and cles.names() == []
    assert services.save_account(None, {**champs, "serveur": "pas un serveur!"}, "x")["state"] == "erreur"
    assert services.save_account(None, {**champs, "port": "abc"}, "x")["state"] == "erreur"
    assert services.save_account(None, champs, "")["state"] == "erreur"


def test_retirer_un_bloc_de_config_garde_le_reste():
    texte = ('[mails]\nmessagerie = "auto"\n\n[mails.comptes.1]\nnom = "A"\n\n# Proton via Bridge\n[mails.comptes.2]\nnom = "B"\n\n'
             '# commentaire de la routine\n[routine]\ndelai = 1\n')
    sans1 = configurer.retirer_section(texte, "mails.comptes.1")
    assert "[mails.comptes.1]" not in sans1 and "# Proton via Bridge" in sans1 and "[mails.comptes.2]" in sans1
    sans2 = configurer.retirer_section(texte, "mails.comptes.2")
    assert "Proton" not in sans2 and "# commentaire de la routine" in sans2 and "[routine]" in sans2
    assert configurer.retirer_section(texte, "mails.comptes.9") == texte
    seule = '[recherche]\nfournisseur = "mixte"\n\n[mails.comptes.1]\nnom = "A"\n'
    assert configurer.retirer_section(seule, "mails.comptes.1").strip() == '[recherche]\nfournisseur = "mixte"'   # la dernière boîte aussi


def test_configurer_retire_la_cle_gardee_dans_athena(monkeypatch):
    import winreg
    ecrit = {}
    class Cle:
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(winreg, "CreateKey", lambda *a: Cle())
    monkeypatch.setattr(winreg, "SetValueEx", lambda k, nom, r, typ, val: ecrit.update({nom: val}))     # jamais le vrai registre
    monkeypatch.setenv("ATHENA_TAVILY_KEY", "")                   # la variable du processus sera remise comme avant le test
    cles.write("ATHENA_TAVILY_KEY", "ancienne-cle-athena-0000")
    configurer.enregistrer_variable("ATHENA_TAVILY_KEY", "nouvelle-cle-setx-1111")
    assert ecrit == {"ATHENA_TAVILY_KEY": "nouvelle-cle-setx-1111"} and cles.read("ATHENA_TAVILY_KEY") is None
    assert cles.get("ATHENA_TAVILY_KEY") == "nouvelle-cle-setx-1111"


def test_acces_agenda_chiffre_et_ancien_fichier_supprime(capsys):
    with open(agenda.TOKEN_PATH, "w", encoding="utf-8") as f:
        json.dump({"refresh_token": "1//jeton-de-test", "scope": agenda.SCOPE, "created": 1}, f)
    assert agenda.is_connected()
    assert not os.path.exists(agenda.TOKEN_PATH)                      # le fichier en clair a disparu
    assert agenda._load_token()["refresh_token"] == "1//jeton-de-test"
    assert "jeton-de-test" not in capsys.readouterr().out
    agenda._save_token({"refresh_token": "1//autre", "scope": agenda.SCOPE, "created": 2})
    assert agenda._load_token()["refresh_token"] == "1//autre" and not os.path.exists(agenda.TOKEN_PATH)
    agenda.disconnect()
    assert not agenda.is_connected()


def test_acces_agenda_garde_si_le_coffre_refuse(monkeypatch):
    with open(agenda.TOKEN_PATH, "w", encoding="utf-8") as f:
        json.dump({"refresh_token": "1//jeton"}, f)
    def refus(data): raise coffre.CoffreError("indisponible")
    monkeypatch.setattr(coffre, "protect", refus)
    assert agenda.is_connected() and os.path.exists(agenda.TOKEN_PATH)    # rien perdu : l'ancien fichier sert encore
    with pytest.raises(agenda.AgendaError): agenda._save_token({"refresh_token": "1//neuf"})


def test_cles_google(chaine):
    assert services.save_google_keys("pas-le-bon-format", "s")["state"] == "erreur"
    r = services.save_google_keys("123-abc.apps.googleusercontent.com", "faux-code-secret")
    assert r["saved"] and services.agenda_status()["keys"] and not services.agenda_status()["connected"]


def test_boites_relues_sans_redemarrer(chaine):
    chaine.write_text('[mails.comptes.1]\nnom = "A"\nserveur = "imap.a.fr"\nutilisateur = "a@a.fr"\nmot_de_passe_env = "ATHENA_MAIL_1_PASSWORD"\n'
                      '[mails.comptes.2]\nnom = "B"\n', encoding="utf-8")                 # la 2e est incomplète : ignorée
    assert config.reload_mail_accounts()
    assert list(config.MAIL_ACCOUNTS) == ["1"] and engine.MAIL_ACCOUNTS is config.MAIL_ACCOUNTS
    chaine.write_text("pas du toml [", encoding="utf-8")
    assert not config.reload_mail_accounts() and list(config.MAIL_ACCOUNTS) == ["1"]
