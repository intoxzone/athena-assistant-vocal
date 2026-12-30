"""Clés et services : ce que l'onglet « Clés et services » des réglages et l'accueil du premier lancement enregistrent.

Sans interface (donc testable) : l'interface appelle ces fonctions dans un fil à part, car les essais passent par Internet.
- Clés d'API (Tavily, Brave, Jooble, clé d'administration Brave) et mots de passe (SearXNG, boîtes mail) : gardés chiffrés
  par le coffre des clés (cles.py). Une clé n'est enregistrée qu'après un essai réussi (ou une limite du jour atteinte :
  la clé est bonne). Jamais de clé entière dans un message ni dans le journal.
- Réglages non secrets (adresse de SearXNG, serveurs des boîtes mail) : écrits dans config.toml, commentaires gardés.
- Tout s'applique tout de suite, sans relancer Athena.
"""
import re

import agenda
import cles
import coffre
import config
import emploi
import engine
import mails
import plateforme
import recherche

KEYS = (
    {"id": "tavily", "name": "Tavily", "var": "TAVILY_KEY_ENV", "role": "Recherche web",
     "help": "Gratuit : 1 000 crédits par mois, sans carte bancaire. Le plus simple pour commencer.",
     "link": "https://app.tavily.com", "cost": "L'essai est gratuit.", "counter": "tavily"},
    {"id": "brave", "name": "Brave Search", "var": "BRAVE_KEY_ENV", "role": "Recherche web",
     "help": "Environ 1 000 requêtes gratuites par mois. Brave demande une carte bancaire à l'inscription : "
             "vérifie qu'aucun rechargement automatique n'est activé.",
     "link": "https://api-dashboard.search.brave.com", "cost": "L'essai coûte 1 requête de ton quota.", "counter": "brave"},
    {"id": "jooble", "name": "Jooble", "var": "JOOBLE_KEY_ENV", "role": "Offres d'emploi",
     "help": "Gratuit : 100 recherches par jour. La clé se demande par un formulaire sur le site de Jooble.",
     "link": "https://fr.jooble.org/api/about", "cost": "L'essai coûte 1 des 100 recherches du jour."},
    {"id": "brave_admin", "name": "Brave : compteur officiel", "var": "BRAVE_ADMIN_KEY_ENV", "role": "Facultatif",
     "help": "Clé « Admin keys » (droit usage:read), créée dans le MÊME compte Brave que la clé de recherche : "
             "le compteur affiche alors le chiffre de Brave au lieu de celui d'Athena.",
     "link": "https://api-dashboard.search.brave.com", "cost": "L'essai est gratuit.", "advanced": True},
)
SEARX_PASSWORD, SEARX_USER = "ATHENA_SEARX_PASSWORD", "ATHENA_SEARX_USER"
GOOGLE_ID, GOOGLE_SECRET = "ATHENA_GOOGLE_CLIENT_ID", "ATHENA_GOOGLE_CLIENT_SECRET"
GOOGLE_LINK = "https://console.cloud.google.com/apis/credentials"
MAIL_PRESETS = {
    "gmail": {"label": "Gmail", "serveur": "imap.gmail.com", "port": 993, "securite": "ssl",
              "help": "Il faut un « mot de passe d'application » (compte Google > Sécurité > Validation en deux étapes > "
                      "Mots de passe des applications), pas ton mot de passe habituel. L'accès IMAP doit être activé dans Gmail."},
    "proton": {"label": "Proton (avec Proton Mail Bridge)", "serveur": "127.0.0.1", "port": 1143, "securite": "starttls",
               "help": "Installe et connecte le logiciel « Proton Mail Bridge » sur ce PC. Le mot de passe est celui que le Bridge "
                       "affiche, pas celui de ton compte Proton."},
    "ovh": {"label": "OVH", "serveur": "ssl0.ovh.net", "port": 993, "securite": "ssl", "help": "Le mot de passe de ta boîte OVH."},
    "autre": {"label": "Autre fournisseur", "serveur": "", "port": 993, "securite": "ssl",
              "help": "Ton fournisseur donne l'adresse de son serveur IMAP (cherche « serveur IMAP » suivi de son nom). "
                      "Port 993 et sécurité SSL dans la plupart des cas."},
}
_HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$")


def result(state, message, saved=False):
    return {"state": state, "message": message, "saved": saved}


# ------------------------------------------------------------------ clés d'API
def key_spec(sid):
    return next(k for k in KEYS if k["id"] == sid)


def env_name(sid):
    return getattr(config, key_spec(sid)["var"])


def key_status(sid):
    """{"source": athena|windows|illisible|None, "masked": "●●●● 8f2a" ou ""}."""
    name = env_name(sid)
    src = cles.source(name)
    return {"source": src, "masked": cles.masked(config.get_secret(name)) if src in ("athena", "windows") else ""}


def test_key(sid, value):
    """(état, explication) : « ok », « reserve » (clé gardée : limite atteinte, service lent…) ou « erreur » (clé refusée)."""
    import configurer
    if sid == "tavily": return configurer.tester_tavily(value)
    if sid == "brave": return configurer.tester_brave(value)
    if sid == "jooble": return configurer.tester_jooble(value)
    if sid == "brave_admin":
        import usage
        try: n, _ = usage.fetch_brave_month(value)
        except usage.BraveUsageError as e: return ("erreur" if getattr(e, "fatal", False) else "reserve"), str(e)
        except Exception as e: return "reserve", f"Brave ne répond pas ({type(e).__name__})"
        return "ok", f"clé acceptée ({n} requête(s) ce mois-ci chez Brave)"
    raise KeyError(sid)


def save_key(sid, value, tester=None):
    """Essaie la clé puis la garde chiffrée. Clé refusée : rien n'est enregistré."""
    value = "".join(str(value or "").split())
    if not value: return result("erreur", "Colle d'abord la clé dans le champ.")
    if len(value) > 400: return result("erreur", "Ce texte est trop long pour être une clé.")
    try:
        state, why = (tester or test_key)(sid, value)
    except Exception as e:
        state, why = "reserve", f"essai impossible ({type(e).__name__})"
    if state == "erreur": return result("erreur", f"Clé refusée : {why}. Rien n'a été enregistré.")
    try:
        cles.write(env_name(sid), value)
    except (coffre.CoffreError, cles.db.Error) as e:
        return result("erreur", f"Impossible d'enregistrer la clé ({type(e).__name__}) : {plateforme.COFFRE} ne répond pas.")
    after_key_change(sid)
    if state == "ok": return result("ok", f"Clé acceptée et enregistrée : {why}.", True)
    return result("reserve", f"Clé enregistrée, mais : {why}.", True)


def delete_key(sid):
    """Retire la clé d'Athena ET la variable de Windows du même nom (créée avant avec setx) : plus rien ne l'utilise."""
    name = env_name(sid)
    cles.delete(name)
    cles.remove_windows(name)
    if sid == "tavily": recherche._tavily["used"] = recherche._tavily["limit"] = None      # crédits d'une clé qui n'existe plus
    after_key_change(sid)
    return result("ok", f"Clé {key_spec(sid)['name']} supprimée.")


def recommended_provider():
    """Comme l'assistant de configuration : « mixte » dès qu'une clé Brave ou Tavily existe, sinon « auto »."""
    has = config.get_secret(config.BRAVE_KEY_ENV) or (config.TAVILY_ACTIVE and config.get_secret(config.TAVILY_KEY_ENV))
    return "mixte" if has else "auto"


def after_key_change(sid):
    """Après un changement de clé : pauses levées (une ancienne clé refusée ne bloque plus), fournisseur mis à jour."""
    recherche._tavily["off_until"] = 0.0; recherche._tavily["error"] = ""; recherche._tavily["checked"] = 0.0
    recherche._brave["off_until"] = 0.0; recherche._brave["error"] = ""
    emploi._jooble_pause["until"] = 0.0; emploi._jooble_pause["why"] = ""
    current = str(config.SEARCH_PROVIDER or "auto").strip().lower()
    if current in ("auto", "mixte"):                       # un fournisseur choisi à la main dans config.toml est gardé
        wanted = recommended_provider()
        if wanted != current:
            config.SEARCH_PROVIDER = wanted
            if hasattr(engine, "SEARCH_PROVIDER"): engine.SEARCH_PROVIDER = wanted
            engine._save_config({"recherche": {"fournisseur": wanted}})


# ------------------------------------------------------------------ SearXNG
def _set_searx(url, user):
    for mod in (config, engine):
        mod.SEARX_URL = url
        if user is not None: mod.SEARX_USER = user


def searx_status():
    return {"url": config.SEARX_URL or "", "user": recherche.searx_user() or "", "password": cles.source(SEARX_PASSWORD)}


def save_searx(url, user, password, tester=None):
    """Essaie le serveur puis enregistre : adresse et utilisateur dans config.toml, mot de passe chiffré. Mot de passe laissé vide = l'actuel."""
    import configurer
    try: url = configurer.normaliser_url(url)
    except ValueError as e: return result("erreur", f"Adresse refusée : {e}.")
    user = str(user or "").strip()
    password = str(password or "") or config.get_secret(SEARX_PASSWORD) or ""
    if not user or not password: return result("erreur", "L'utilisateur et le mot de passe sont nécessaires.")
    engines = list(config.MIX_SEARX_ENGINES or configurer.MOTEURS_DEFAUT)
    try:
        state, why = (tester or configurer.tester_searxng)(url, user, password, engines)
    except Exception as e:
        state, why = "erreur", f"essai impossible ({type(e).__name__})"
    if state == "erreur": return result("erreur", f"SearXNG refusé : {why}. Rien n'a été enregistré.")
    try:
        if config.get_secret(SEARX_PASSWORD) != password: cles.write(SEARX_PASSWORD, password)
        if cles.source(SEARX_USER): cles.write(SEARX_USER, user)          # une variable ATHENA_SEARX_USER passerait avant config.toml
    except (coffre.CoffreError, cles.db.Error) as e:
        return result("erreur", f"Impossible d'enregistrer le mot de passe ({type(e).__name__}).")
    problem = engine._save_config({"recherche": {"url": url, "utilisateur": user}})
    _set_searx(url, user)
    after_key_change("searxng")
    note = "" if not problem else " (config.toml n'a pas pu être modifié : réglage valable jusqu'à la fermeture d'Athena)"
    if state == "ok": return result("ok", f"SearXNG accepté et enregistré : {why}{note}.", True)
    return result("reserve", f"SearXNG enregistré, mais : {why}{note}.", True)


def remove_searx():
    for name in (SEARX_PASSWORD, SEARX_USER):
        cles.delete(name); cles.remove_windows(name)
    engine._save_config({"recherche": {"url": "", "utilisateur": ""}})
    _set_searx("", "")
    after_key_change("searxng")
    return result("ok", "SearXNG retiré : Athena cherche avec tes autres fournisseurs.")


# ------------------------------------------------------------------ boîtes mail
def accounts():
    """Boîtes de config.toml, dans l'ordre : {"id", "nom", "utilisateur", "serveur", "port", "securite", "password"} (password = source)."""
    out = []
    for cid, acc in sorted(config.MAIL_ACCOUNTS.items(), key=lambda kv: (len(kv[0]), kv[0])):
        out.append({"id": cid, **{k: acc.get(k) for k in ("nom", "utilisateur", "serveur", "port", "securite")},
                    "password": cles.source(acc.get("mot_de_passe_env", ""))})
    return out


def _check_account(f):
    nom, user, host = (str(f.get(k) or "").strip() for k in ("nom", "utilisateur", "serveur"))
    sec = str(f.get("securite") or "ssl")
    try: port = int(f.get("port"))
    except (TypeError, ValueError): port = 0
    if not nom or len(nom) > 40: return None, "Donne un nom à la boîte (40 caractères au plus), par exemple « Gmail »."
    if not user or len(user) > 200 or any(c.isspace() for c in user): return None, "L'adresse de connexion (souvent ton adresse mail) est nécessaire."
    if not _HOST_RE.match(host): return None, "L'adresse du serveur IMAP n'est pas valide (exemple : imap.gmail.com)."
    if not 1 <= port <= 65535: return None, "Le port doit être un nombre entre 1 et 65535 (993 la plupart du temps)."
    if sec not in ("ssl", "starttls"): return None, "La sécurité doit être SSL ou STARTTLS."
    return {"nom": nom, "serveur": host, "port": port, "securite": sec, "utilisateur": user}, None


def save_account(cid, fields, password, tester=None):
    """Ajoute (cid None) ou modifie une boîte : essai de connexion en lecture seule, puis config.toml + mot de passe chiffré.
    Mot de passe laissé vide en modification = l'actuel."""
    acc, problem = _check_account(fields)
    if problem: return result("erreur", problem)
    old = config.MAIL_ACCOUNTS.get(str(cid)) if cid is not None else None
    if cid is not None and old is None: return result("erreur", "Cette boîte n'existe plus : ferme le formulaire et recommence.")
    if old is None:
        ids = [int(k) for k in config.MAIL_ACCOUNTS if str(k).isdigit()]
        cid = str(max(ids, default=0) + 1)
        acc["mot_de_passe_env"] = f"ATHENA_MAIL_{cid}_PASSWORD"
    else:
        acc["mot_de_passe_env"] = old["mot_de_passe_env"]
    password = str(password or "")
    secret = password or (config.get_secret(acc["mot_de_passe_env"]) if old else "") or ""
    if not secret: return result("erreur", "Le mot de passe est nécessaire.")
    try:
        n = (tester or mails.test_account)(acc, secret)
    except mails.MailError as e:
        return result("erreur", f"Connexion refusée : {e}. Rien n'a été enregistré.")
    try:
        if password: cles.write(acc["mot_de_passe_env"], password)
    except (coffre.CoffreError, cles.db.Error) as e:
        return result("erreur", f"Impossible d'enregistrer le mot de passe ({type(e).__name__}).")
    problem = engine._save_config({f"mails.comptes.{cid}": acc})
    if problem: return result("erreur", f"config.toml n'a pas pu être modifié ({problem}) : boîte non enregistrée.")
    config.reload_mail_accounts()
    return result("ok", f"Boîte « {acc['nom']} » enregistrée : connexion réussie ({n} mail(s) dans la boîte de réception).", True)


def delete_account(cid):
    acc = config.MAIL_ACCOUNTS.get(str(cid))
    if acc is None: return result("erreur", "Cette boîte n'existe plus.")
    problem = engine._save_config({f"mails.comptes.{cid}": None})
    if problem: return result("erreur", f"config.toml n'a pas pu être modifié ({problem}) : boîte gardée.")
    env = acc.get("mot_de_passe_env", "")
    if env and not any(a.get("mot_de_passe_env") == env for k, a in config.MAIL_ACCOUNTS.items() if k != str(cid)):
        cles.delete(env); cles.remove_windows(env)
    config.reload_mail_accounts()
    return result("ok", f"Boîte « {acc.get('nom', '')} » retirée.")


# ------------------------------------------------------------------ agenda Google
def agenda_status():
    return {"keys": bool(config.get_secret(GOOGLE_ID) and config.get_secret(GOOGLE_SECRET)), "connected": agenda.is_connected(),
            "id_source": cles.source(GOOGLE_ID)}


def save_google_keys(client_id, client_secret):
    client_id, client_secret = "".join(str(client_id or "").split()), "".join(str(client_secret or "").split())
    if not client_id and not client_secret: return result("erreur", "Colle l'identifiant client et la clé secrète.")
    if client_id and not client_id.endswith(".apps.googleusercontent.com"):
        return result("erreur", "L'identifiant client se termine par « .apps.googleusercontent.com » : vérifie que tu as copié le bon.")
    try:
        if client_id: cles.write(GOOGLE_ID, client_id)
        if client_secret: cles.write(GOOGLE_SECRET, client_secret)
    except (coffre.CoffreError, cles.db.Error) as e:
        return result("erreur", f"Impossible d'enregistrer les clés ({type(e).__name__}).")
    agenda._access["token"], agenda._access["expires"] = None, 0.0
    return result("ok", "Clés Google enregistrées. Clique maintenant sur « Connecter mon agenda Google ».", True)


def connect_agenda(log=print, open_browser=True):
    """Ouvre le navigateur pour autoriser la lecture des agendas (jusqu'à 4 minutes d'attente)."""
    try:
        n = agenda.connect(config.get_secret(GOOGLE_ID), config.get_secret(GOOGLE_SECRET), log=log, open_browser=open_browser)
    except agenda.AgendaError as e:
        return result("erreur", f"Connexion impossible : {e}.")
    except Exception as e:
        return result("erreur", f"Connexion impossible ({type(e).__name__}).")
    return result("ok", f"Agenda connecté : {n} agenda(s) trouvé(s). Demande « j'ai quoi de prévu aujourd'hui ? ».", True)


def disconnect_agenda():
    agenda.disconnect()
    return result("ok", "Accès à l'agenda oublié. Pour le retirer aussi chez Google : ton compte Google > Sécurité > Applications tierces.")


def search_ready():
    """True si au moins un fournisseur de recherche web est utilisable."""
    return bool(recherche.search_mode())
