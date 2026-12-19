"""Mails (mails.py) avec un FAUX serveur IMAP : aucune connexion réelle, aucun vrai mot de passe.
Vérifie surtout la lecture seule (rien n'est marqué « lu » ni modifié) et le choix du bouton de messagerie."""
from email.message import EmailMessage

import pytest

import config
import mails

COMPTE = {"nom": "Perso", "serveur": "imap.exemple.invalid", "port": 993, "securite": "ssl", "utilisateur": "moi", "mot_de_passe_env": "ATHENA_ESSAI_MDP"}


def faux_mail(sujet, de, texte, html=False):
    m = EmailMessage()
    m["Subject"], m["From"], m["Date"] = sujet, de, "Fri, 18 Dec 2026 09:30:00 +0100"
    if html: m.set_content(texte, subtype="html")
    else: m.set_content(texte)
    return m.as_bytes()


class FauxIMAP:
    """Serveur IMAP imité. Note chaque commande ; n'accepte que la lecture."""
    def __init__(self, host, port, ssl_context=None, timeout=None):
        self.commandes = [("connexion", host, port)]
        FauxIMAP.dernier = self
    def login(self, user, pwd):
        if pwd != "bon-mot-de-passe": raise mails.imaplib.IMAP4.error("refusé")
        self.commandes.append(("login", user))
    def select(self, boite, readonly=False): self.commandes.append(("select", boite, readonly)); return "OK", [b"3"]
    def search(self, charset, *criteres): self.commandes.append(("search",) + criteres); return "OK", [b"1 2 3"]
    def fetch(self, num, quoi):
        self.commandes.append(("fetch", num, quoi))
        corps = {b"1": faux_mail("Ancien", "A <a@exemple.fr>", "Bonjour"),
                 b"2": faux_mail("Facture", "Banque <b@exemple.fr>", "<p>Voir <a href='https://pi.ege/x'>ici</a> https://pi.ege/y</p>", html=True),
                 b"3": faux_mail("Réunion", "Chef <c@exemple.fr>", "> message cité\nRDV lundi à 10 h")}[num]
        return "OK", [(b"1 (BODY[] {10}", corps), b")"]
    def store(self, *a): raise AssertionError("STORE interdit : Athena ne doit rien modifier")
    def expunge(self, *a): raise AssertionError("EXPUNGE interdit")
    def logout(self): self.commandes.append(("logout",))


@pytest.fixture
def serveur(monkeypatch):
    monkeypatch.setattr(mails.imaplib, "IMAP4_SSL", FauxIMAP)
    monkeypatch.setenv("ATHENA_ESSAI_MDP", "bon-mot-de-passe")
    monkeypatch.setattr(config, "MAIL_MAX", 2)
    return FauxIMAP


def test_lecture_seule_et_plus_recents_d_abord(serveur):
    lus = mails.fetch_unread_mails(COMPTE)
    cmds = serveur.dernier.commandes
    assert ("select", "INBOX", True) in cmds                                     # boîte ouverte en lecture seule
    assert all("PEEK" in c[2] for c in cmds if c[0] == "fetch")                    # BODY.PEEK : rien n'est marqué « lu »
    assert cmds[-1] == ("logout",)
    assert lus.total == 3 and [m["subject"] for m in lus] == ["Réunion", "Facture"]   # 2 plus récents lus sur 3 non lus
    assert lus[0]["text"] == "RDV lundi à 10 h"                                    # citation retirée
    assert "pi.ege" not in lus[1]["text"] and "Voir" in lus[1]["text"]             # HTML nettoyé, liens retirés
    assert lus[0]["name"] == "Chef" and lus[0]["addr"] == "c@exemple.fr" and lus[0]["date"]


def test_mot_de_passe_absent_ou_refuse(serveur, monkeypatch):
    monkeypatch.delenv("ATHENA_ESSAI_MDP")
    with pytest.raises(mails.MailError, match="mot de passe absent"):
        mails.fetch_unread_mails(COMPTE)
    monkeypatch.setenv("ATHENA_ESSAI_MDP", "mauvais")
    with pytest.raises(mails.MailError, match="connexion refusée") as err:
        mails.fetch_unread_mails(COMPTE)
    assert "mauvais" not in str(err.value)                                        # jamais le mot de passe dans le message
    assert serveur.dernier.commandes[-1] == ("logout",)


def test_serveur_injoignable(monkeypatch):
    def panne(*a, **k): raise OSError("pas de réseau")
    monkeypatch.setattr(mails.imaplib, "IMAP4_SSL", panne)
    monkeypatch.setenv("ATHENA_ESSAI_MDP", "x")
    with pytest.raises(mails.MailError, match="injoignable"):
        mails.fetch_unread_mails(COMPTE)


def test_capsules_pour_l_interface():
    boite = mails.MailList([{"from": "Chef <c@exemple.fr>", "subject": "", "date": "18/12 09:30"}], total=4)
    data = mails.mail_data([("Perso", boite), ("Vide", mails.MailList())], errors=["Pro : serveur injoignable"])
    assert data["boxes"] == [{"name": "Perso", "total": 4, "mails": [{"when": "18/12 09:30", "subject": "(sans objet)", "name": "Chef", "addr": "c@exemple.fr"}]}]
    assert data["errors"] == ["⚠ Boîte illisible — Pro : serveur injoignable"]
    assert mails.mail_data([("Perso", boite)], listing=False)["boxes"][0]["mails"] == []      # routine : le nombre seulement


@pytest.mark.parametrize("acc, attendu", [
    ({"serveur": "imap.gmail.com"}, "https://mail.google.com/"),
    ({"serveur": "127.0.0.1", "port": 1143}, "https://mail.proton.me/"),                     # Proton Bridge
    ({"serveur": "ssl0.ovh.net"}, None),                                                       # inconnu : pas deviné
    ({"serveur": "ssl0.ovh.net", "webmail": "https://www.ovh.com/mail/"}, "https://www.ovh.com/mail/"),
    ({"serveur": "x", "webmail": "javascript:alert(1)"}, None),                                # seulement http(s)
])
def test_adresse_web_des_boites(acc, attendu):
    assert mails.webmail_of(acc) == attendu


def test_choix_du_bouton(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "MAIL_ACCOUNTS", {"1": {"nom": "Gmail", "serveur": "imap.gmail.com"}, "2": {"nom": "OVH", "serveur": "ssl0.ovh.net"}})
    monkeypatch.setattr(mails, "installed_mail_apps", lambda: [])
    for choix, attendu in [("aucun", []), ("web", ["Gmail"]), ("auto", ["Gmail"])]:          # auto sans logiciel installé : les webmails
        monkeypatch.setattr(config, "MAIL_APP", choix)
        assert [c["name"] for c in mails.mail_targets()] == attendu
    exe = tmp_path / "MonMail.exe"; exe.write_bytes(b"")
    monkeypatch.setattr(config, "MAIL_APP", str(exe))                                          # chemin d'un .exe
    assert mails.mail_targets() == [{"kind": "app", "name": "MonMail", "exe": str(exe), "args": []}]
    monkeypatch.setattr(config, "MAIL_APP", str(tmp_path / "absent.exe"))
    assert mails.mail_targets() == []


def test_ouvrir_refuse_une_adresse_douteuse():
    with pytest.raises(mails.MailError):
        mails.open_mail_target({"kind": "web", "url": "file:///C:/Windows/win.ini"})
    with pytest.raises(mails.MailError, match="introuvable"):
        mails.open_mail_target({"kind": "app", "name": "Outlook", "exe": "C:/nexiste/pas/outlook.exe"})


def test_assistant_de_configuration_lit_le_bon_reglage(monkeypatch, engine):
    # configurer.py change le réglage le temps de décrire ce que le bouton ouvrira : il doit agir sur config.py (lu par mails.py)
    import configurer
    monkeypatch.setattr(configurer, "engine", engine)                        # chargé par main() en vrai
    monkeypatch.setattr(config, "MAIL_ACCOUNTS", {"1": {"nom": "Gmail", "serveur": "imap.gmail.com"}})
    monkeypatch.setattr(config, "MAIL_APP", "auto")
    assert configurer.nom_messagerie("web") == "navigateur (Gmail)"
    assert configurer.nom_messagerie("aucun") == "aucun bouton"
    assert config.MAIL_APP == "auto"                                                          # remis comme avant


def test_moteur_redonne_les_noms(engine):
    for nom in ("is_mail_request", "fetch_unread_mails", "mail_targets", "open_mail_target", "MailError", "spoken_mail_count"):
        assert getattr(engine, nom) is getattr(mails, nom)
