"""Assistant de configuration d'Athena : recherche web (SearXNG, Brave, Tavily), audio (micro, sortie) et messagerie (bouton « Ouvrir »).

Lancé à la fin de l'installation (installer.ps1), ou plus tard par Configurer.bat. Il pose des questions dans la console, puis écrit :
  - config.toml, section [recherche] : l'adresse et l'utilisateur de SearXNG, et le fournisseur ; section [mails] : la messagerie, et l'adresse
    web de chaque boîte. Les commentaires et les autres réglages sont conservés, et la version d'avant est gardée dans config.toml.bak ;
  - la base athena.db : le micro et la sortie audio (le même réglage que la fenêtre « Audio » d'Athena) ;
  - les variables d'environnement de l'utilisateur Windows : mot de passe et clés. JAMAIS dans un fichier, jamais affichés.
Entrée garde toujours la valeur actuelle : on peut relancer l'assistant sans rien perdre."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from urllib.parse import urlparse, urlunparse

ICI = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(ICI, "config.toml")
EXEMPLE = os.path.join(ICI, "config.exemple.toml")
URL_EXEMPLE = "ton-searxng.exemple.fr"               # adresse fictive de config.exemple.toml : pas un vrai serveur
MOTEURS_DEFAUT = ["google cse", "bing"]
LIEN_BRAVE = "https://api-dashboard.search.brave.com"
LIEN_TAVILY = "https://app.tavily.com"
LIEN_JOOBLE = "https://fr.jooble.org/api/about"

engine = None                                        # moteur d'Athena, chargé par main() (il prend quelques secondes)


# ------------------------------------------------------------------ saisie et affichage
ORANGE, VERT, JAUNE, GRIS, GRAS = "38;2;245;90;13", "38;2;120;200;130", "38;2;240;190;80", "38;2;145;150;158", "1"     # orange = celui d'Athena
LARGEUR = 72
_couleurs = False                                    # activées par activer_couleurs() si la console sait les afficher


def activer_couleurs():
    """Couleurs seulement dans une vraie console qui les accepte (et pas si la variable NO_COLOR existe) : sinon, texte simple."""
    global _couleurs
    if not sys.stdout.isatty() or os.environ.get("NO_COLOR"): return
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        k.GetStdHandle.restype = wintypes.HANDLE
        sortie, mode = wintypes.HANDLE(k.GetStdHandle(-11)), wintypes.DWORD()
        _couleurs = bool(k.GetConsoleMode(sortie, ctypes.byref(mode)) and k.SetConsoleMode(sortie, mode.value | 0x0004))
    except Exception: _couleurs = False


def teinte(texte, *styles): return f"\x1b[{';'.join(styles)}m{texte}\x1b[0m" if _couleurs else str(texte)
def info(texte=""): print(f"  {teinte(texte, GRIS)}" if texte else "")
def ok(texte): print(f"  {teinte('[OK]', VERT, GRAS)} {texte}")
def attention(texte): print(f"  {teinte('[!]', JAUNE, GRAS)}  {texte}")
def invite(question, aide=""): return f"  {teinte('>', ORANGE, GRAS)} {question}{' ' + teinte(aide, GRIS) if aide else ''} : "


def cadre(lignes, couleur=ORANGE):
    """Lignes [(texte, styles)] dans un cadre."""
    print("\n  " + teinte("╭" + "─" * (LARGEUR - 2) + "╮", couleur))
    for texte, styles in lignes:
        texte = texte if len(texte) <= LARGEUR - 6 else texte[:LARGEUR - 7] + "…"
        print("  " + teinte("│", couleur) + "  " + (teinte(texte, *styles) if styles else texte) + " " * (LARGEUR - 4 - len(texte)) + teinte("│", couleur))
    print("  " + teinte("╰" + "─" * (LARGEUR - 2) + "╯", couleur))


def titre(numero, texte):
    reste = LARGEUR - len(texte) - len(numero) - 5
    print(f"\n\n  {teinte('──', ORANGE)} {teinte(numero, ORANGE, GRAS)} {teinte(texte, GRAS)} {teinte('─' * reste, ORANGE)}")


def sous_titre(texte): print(f"\n  {teinte(texte, ORANGE, GRAS)}")


def demander(question, defaut="", aide=""):
    """Réponse tapée, sans les espaces autour ; Entrée seule = `defaut`."""
    rep = input(invite(question, aide or (f"[{defaut}]" if defaut else ""))).strip()
    return rep or defaut


def oui_non(question, defaut=False):
    while True:
        rep = input(invite(question, "(O/n)" if defaut else "(o/N)")).strip().lower()
        if not rep: return defaut
        if rep in ("o", "oui", "y", "yes"): return True
        if rep in ("n", "non", "no"): return False
        info("Réponds par o (oui) ou n (non).")


def _presse_papiers():
    """Texte du presse-papiers (pour Ctrl+V : la lecture touche par touche ne reçoit pas le collage)."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw"],
                           capture_output=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.stdout.decode("utf-8", "ignore").strip("\r\n")
    except (OSError, subprocess.SubprocessError):
        return ""


def demander_secret(question, aide=""):
    """Saisie masquée par des étoiles (Ctrl+V et clic droit collent). Entrée seule = chaîne vide."""
    import msvcrt
    print(invite(question, aide), end="", flush=True)
    texte = ""
    while True:
        c = msvcrt.getwch()
        if c in "\r\n": break
        if c == "\x03": print(); raise KeyboardInterrupt
        if c in "\x00\xe0" and msvcrt.kbhit():          # flèches, touches de fonction : ignorées
            msvcrt.getwch(); continue
        if c == "\b":
            if texte: texte = texte[:-1]; print("\b \b", end="", flush=True)
            continue
        ajout = "".join(x for x in (_presse_papiers() if c == "\x16" else c) if x.isprintable())
        texte += ajout
        print("*" * len(ajout), end="", flush=True)
    print()
    return texte.strip()


# ------------------------------------------------------------------ config.toml et variables d'environnement
def toml_texte(valeur):
    if isinstance(valeur, list): return "[" + ", ".join(toml_texte(v) for v in valeur) + "]"
    return json.dumps(valeur, ensure_ascii=False).replace("\x7f", "\\u007f")


def modifier_toml(texte, section, valeurs):
    """Change des valeurs (textes, nombres, vrai/faux ou listes écrites sur une ligne) d'une section en gardant le reste du fichier, commentaires compris. Un réglage
    absent est ajouté en tête de section. Le résultat est relu : si autre chose que ces réglages a changé, ValueError (rien n'est écrit)."""
    avant = tomllib.loads(texte)
    lignes = texte.split("\n")
    debut = next((i for i, l in enumerate(lignes) if re.match(rf"\s*\[{re.escape(section)}\]\s*(#.*)?$", l)), None)
    if debut is None:
        while lignes and not lignes[-1].strip(): lignes.pop()
        lignes += ["", f"[{section}]", ""]
        debut = len(lignes) - 2
    fin = next((i for i in range(debut + 1, len(lignes)) if re.match(r"\s*\[[^\]=]+\]\]?\s*(#.*)?$", lignes[i])), len(lignes))
    ajout = debut + 1                                 # réglages absents : ajoutés en tête de section, dans l'ordre donné
    for cle, valeur in valeurs.items():
        motif = re.compile(rf"""^(\s*{re.escape(cle)}\s*=\s*)("(?:[^"\\]|\\.)*"|'[^']*'|\[[^\]]*\]|[-+]?\d[\d_]*(?:\.\d+)?(?:[eE][-+]?\d+)?|true|false)(\s*(?:#.*)?)$""")
        for i in range(debut + 1, fin):
            m = motif.match(lignes[i])
            if m:
                lignes[i] = m[1] + toml_texte(valeur) + m[3]
                break
        else:
            lignes.insert(ajout, f"{cle} = {toml_texte(valeur)}")
            ajout += 1; fin += 1
    nouveau = "\n".join(lignes)
    attendu = tomllib.loads(texte)                                # copie ; une section « a.b.c » est rangée dans attendu["a"]["b"]["c"]
    place = attendu
    for nom in section.split("."): place = place.setdefault(nom, {})
    place.update(valeurs)
    if tomllib.loads(nouveau) != attendu: raise ValueError("modification de config.toml incertaine")
    return nouveau


def retirer_section(texte, section):
    """Retire un bloc [section] (ses réglages et ses commentaires) en gardant le reste du fichier. Les commentaires juste avant
    le bloc suivant restent avec lui. Le résultat est relu : si autre chose a changé, ValueError (rien n'est écrit)."""
    avant = tomllib.loads(texte)
    lignes = texte.split("\n")
    debut = next((i for i, l in enumerate(lignes) if re.match(rf"\s*\[{re.escape(section)}\]\s*(#.*)?$", l)), None)
    if debut is None: return texte
    fin = next((i for i in range(debut + 1, len(lignes)) if re.match(r"\s*\[[^\]=]+\]\]?\s*(#.*)?$", lignes[i])), len(lignes))
    if fin < len(lignes):
        while fin - 1 > debut and (not lignes[fin - 1].strip() or lignes[fin - 1].lstrip().startswith("#")): fin -= 1
    while debut > 0 and lignes[debut - 1].lstrip().startswith("#") and not lignes[debut - 1].lstrip("# ").startswith("["):
        debut -= 1                                    # commentaire collé juste au-dessus du bloc : il part avec lui
    reste = lignes[:debut] + lignes[fin:]
    while debut < len(reste) and debut > 0 and not reste[debut - 1].strip() and not reste[debut].strip(): del reste[debut]
    nouveau = "\n".join(reste)
    place, noms = avant, section.split(".")
    for nom in noms[:-1]: place = place.get(nom, {})
    place.pop(noms[-1], None)
    def sans_vides(d):                                # [mails.comptes] vidé de sa dernière boîte : la table vide disparaît aussi
        return {k: sans_vides(v) for k, v in d.items() if not (isinstance(v, dict) and not sans_vides(v))} if isinstance(d, dict) else d
    if sans_vides(tomllib.loads(nouveau)) != sans_vides(avant): raise ValueError("retrait du bloc de config.toml incertain")
    return nouveau


def lire_config():
    with open(CONFIG, encoding="utf-8-sig", newline="") as f: return f.read()


_sauvegarde_faite = False


def ecrire_config(valeurs, section="recherche"):
    """Écrit ces réglages dans une section. Sans BOM (Python refuserait de lire le fichier), fins de ligne d'origine gardées.
    config.toml.bak garde la version d'AVANT l'assistant (une seule copie par lancement)."""
    global _sauvegarde_faite
    brut = lire_config()
    crlf = "\r\n" in brut
    texte = brut.replace("\r\n", "\n")
    nouveau = modifier_toml(texte, section, valeurs)
    if nouveau == texte: return False
    if not _sauvegarde_faite:
        shutil.copyfile(CONFIG, CONFIG + ".bak"); _sauvegarde_faite = True
    with open(CONFIG + ".tmp", "w", encoding="utf-8", newline="") as f: f.write(nouveau.replace("\n", "\r\n") if crlf else nouveau)
    os.replace(CONFIG + ".tmp", CONFIG)
    return True


def enregistrer_variable(nom, valeur):
    """Comme `setx`, mais la valeur ne passe pas par une ligne de commande (visible des autres programmes)."""
    import ctypes
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Environment") as cle:
        winreg.SetValueEx(cle, nom, 0, winreg.REG_SZ, valeur)
    os.environ[nom] = valeur
    try:                                             # une ancienne valeur gardée dans Athena (réglages) passerait avant : on la retire
        import cles
        cles.delete(nom)
    except Exception: pass
    try:                                             # prévient l'Explorateur : les programmes lancés ensuite voient la nouvelle valeur
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, ctypes.c_wchar_p("Environment"), 0x0002, 2000, None)
    except Exception: pass


# ------------------------------------------------------------------ recherche web
def normaliser_url(saisie):
    """Adresse de recherche complète (https:// et /search ajoutés au besoin), ou ValueError avec une explication."""
    s = saisie.strip()
    if "://" not in s: s = "https://" + s
    u = urlparse(s)
    if u.scheme not in ("http", "https") or not u.hostname or " " in s: raise ValueError("cette adresse n'est pas valide (exemple : https://recherche.mondomaine.fr)")
    if u.username or u.password: raise ValueError("n'écris pas le mot de passe dans l'adresse : il est demandé ensuite")
    chemin = u.path.rstrip("/")
    return urlunparse((u.scheme, u.netloc, chemin if chemin.endswith("/search") else chemin + "/search", "", "", ""))


def tester_searxng(url, utilisateur, mot_de_passe, moteurs):
    """(état, explication) : « ok », « reserve » (le serveur répond, mais sans résultat) ou « erreur ». Jamais le mot de passe dans le message."""
    import requests
    try:
        r = requests.get(url, params={"q": "météo Paris", "format": "json", "engines": ",".join(moteurs)}, timeout=15, auth=(utilisateur, mot_de_passe))
    except requests.exceptions.RequestException as e:
        return "erreur", f"serveur injoignable ({type(e).__name__}) : vérifie l'adresse"
    if r.status_code == 401: return "erreur", "utilisateur ou mot de passe refusé (401)"
    if r.status_code == 403: return "erreur", "accès refusé (403) : active le format « json » dans search.formats du settings.yml de SearXNG"
    if r.status_code == 429: return "erreur", "trop de requêtes (429) : la protection anti-robots (limiter) de SearXNG bloque Athena"
    if r.status_code != 200: return "erreur", f"réponse inattendue (HTTP {r.status_code})"
    try: data = r.json()
    except ValueError: data = None
    if not isinstance(data, dict) or "results" not in data:
        return "erreur", "ce n'est pas une réponse SearXNG en JSON : vérifie l'adresse, et que le format « json » est activé"
    if not data["results"]:
        return "reserve", f"le serveur répond, mais sans résultat avec les moteurs {', '.join(moteurs)} (réglage moteurs_mixte de config.toml)"
    return "ok", f"{len(data['results'])} résultat(s)"


def tester_brave(cle):
    """(état, explication). Coûte 1 requête du quota."""
    import brave
    try: brave.search(cle, "météo Paris", count=1)
    except brave.BraveError as e: return ("erreur" if e.fatal else "reserve"), str(e)
    return "ok", "clé acceptée"


def tester_tavily(cle):
    """(état, explication). Lit seulement les crédits utilisés : gratuit."""
    import tavily
    try: utilises, plafond = tavily.usage(cle)
    except tavily.TavilyError as e: return ("erreur" if e.fatal else "reserve"), str(e)
    return "ok", f"clé acceptée ({utilises} / {plafond} crédits utilisés)" if plafond else "clé acceptée"


def tester_jooble(cle):
    """(état, explication). Une vraie recherche : coûte 1 des 100 requêtes du jour."""
    import jooble
    try: offres = jooble.search(cle, "cariste", "Paris", count=1, timeout=15)
    except jooble.JoobleError as e: return ("erreur" if e.fatal else "reserve"), str(e)
    return "ok", "clé acceptée" + (" (offres reçues)" if offres else "")


def configurer_searxng(actuel):
    """Réglages de SearXNG : {"url", "utilisateur"} (vides = sans SearXNG). Le mot de passe n'est enregistré que si l'essai est concluant ou accepté."""
    url0 = str(actuel.get("url") or "")
    if URL_EXEMPLE in url0: url0 = ""
    mdp0 = engine.get_secret("ATHENA_SEARX_PASSWORD") or ""
    sous_titre("SearXNG")
    info("Un moteur de recherche que l'on héberge sur son propre serveur.")
    info("Si ce nom ne te dit rien, réponds non : Athena cherchera avec Brave et Tavily.")
    print()
    sans = {"url": "", "utilisateur": ""}
    if not oui_non("As-tu un serveur SearXNG ?", bool(url0 and mdp0)): return sans
    print()
    info("Il doit demander un utilisateur et un mot de passe (Athena ne sait pas")
    info("utiliser un SearXNG ouvert), et accepter le format « json ».")
    print()
    user0 = engine.get_secret("ATHENA_SEARX_USER") or (str(actuel.get("utilisateur") or "") if url0 else "")
    moteurs = [str(m) for m in actuel.get("moteurs_mixte") or MOTEURS_DEFAUT if str(m) != "braveapi"] or MOTEURS_DEFAUT
    while True:
        try: url = normaliser_url(demander("Adresse du serveur", url0))
        except ValueError as e:
            attention(str(e)); continue
        user = demander("Utilisateur", user0)
        saisi = demander_secret("Mot de passe", "(Entrée = garder l'actuel)" if mdp0 else "")
        mdp = saisi or mdp0
        if not user or not mdp:
            attention("il faut un utilisateur et un mot de passe")
        elif urlparse(url).scheme == "http" and not oui_non("Adresse en http : le mot de passe voyagera en clair. Continuer ?"):
            pass
        else:
            info("Essai en cours…")
            etat, detail = tester_searxng(url, user, mdp, moteurs)
            (ok if etat == "ok" else attention)(f"SearXNG : {detail}")
            if etat != "erreur" or oui_non("Garder quand même ces réglages ?"):
                if mdp != mdp0: enregistrer_variable("ATHENA_SEARX_PASSWORD", mdp)
                if engine.get_secret("ATHENA_SEARX_USER"): enregistrer_variable("ATHENA_SEARX_USER", user)      # elle passe avant config.toml
                return {"url": url, "utilisateur": user}
        if not oui_non("Recommencer la saisie ?", True):
            info("Athena se passera de SearXNG.")
            return sans
        url0, user0 = url, user


def configurer_cle(nom, variable, lien, essai, note):
    """Demande une clé (Entrée = garder l'actuelle, ou passer). Retourne True si une clé est en place."""
    presente = bool(engine.get_secret(variable))
    sous_titre(nom)
    for ligne in note: info(ligne)
    print(f"  {teinte('Créer une clé :', GRIS)} {lien}\n")
    while True:
        cle = demander_secret(f"Clé {nom}", "(déjà enregistrée, Entrée = la garder)" if presente else "(Entrée = passer)")
        if not cle:
            if presente: ok("clé gardée")
            else: info("Passé.")
            return presente
        if re.search(r"\s", cle):
            attention("une clé ne contient pas d'espace : recopie-la"); continue
        etat, detail = essai(cle)
        (ok if etat == "ok" else attention)(f"{nom} : {detail}")
        if etat == "erreur": continue                # clé refusée : on la redemande (Entrée pour passer)
        enregistrer_variable(variable, cle)
        return True


def configurer_recherche():
    titre("1/3", "Recherche web")
    actuel = tomllib.loads(lire_config()).get("recherche", {})
    valeurs = configurer_searxng(actuel)
    searx = bool(valeurs["url"])
    brave = configurer_cle("Brave", "ATHENA_BRAVE_KEY", LIEN_BRAVE + " (« API Keys », pas « Admin keys »)", tester_brave,
                           ["Environ 1 000 recherches gratuites par mois. Brave demande une carte bancaire.", "Vérifier la clé coûte 1 recherche."])
    tavily = configurer_cle("Tavily", "ATHENA_TAVILY_KEY", LIEN_TAVILY, tester_tavily, ["1 000 recherches gratuites par mois, sans carte bancaire."])
    configurer_cle("Jooble (offres d'emploi)", "ATHENA_JOOBLE_KEY", LIEN_JOOBLE + " (formulaire de demande de clé)", tester_jooble,
                   ["Facultatif : de vraies annonces pour « cherche des offres d'emploi de cariste ».",
                    "Gratuit, 100 recherches par jour. Sans clé, Athena cherche les offres sur le web.", "Vérifier la clé coûte 1 recherche."])
    # « mixte » limite SearXNG à quelques moteurs (Brave et Tavily complètent) : s'il est seul, « auto » lui laisse tous les siens
    force = str(actuel.get("fournisseur") or "").strip().lower()
    if {"brave": brave, "tavily": tavily, "searxng": searx}.get(force): info(f"Réglage fournisseur = \"{force}\" gardé (tu l'as choisi dans config.toml).")
    else: valeurs["fournisseur"] = "mixte" if (brave or tavily) else "auto"
    ecrire_config(valeurs)
    noms = [n for n, actif in (("Tavily", tavily), ("Brave", brave), ("SearXNG", searx)) if actif]
    print()
    if not noms:
        attention("Aucun moteur de recherche : Athena répondra sans chercher sur Internet.")
        info("Relance Configurer.bat quand tu auras une clé.")
    return " + ".join(noms) or "désactivée"


# ------------------------------------------------------------------ audio
def choisir_appareil(quoi, noms, defaut_windows, actuel):
    """Nom choisi, ou "" pour « celui de Windows » (comme la fenêtre « Audio » d'Athena)."""
    courant = actuel if actuel in noms else ""
    sous_titre(quoi)
    for i, n in enumerate([f"Celui de Windows ({defaut_windows or 'inconnu'})", *noms]):
        choisi = (n == courant) if i else not courant
        print(f"    {teinte(str(i), ORANGE, GRAS)}  {teinte(n, GRAS) if choisi else n}" + (f"  {teinte('<- actuel', VERT)}" if choisi else ""))
    print()
    while True:
        rep = demander("Numéro", aide="(Entrée = garder l'actuel)")
        if not rep: return courant
        if rep.isascii() and rep.isdigit() and int(rep) <= len(noms): return noms[int(rep) - 1] if int(rep) else ""
        info(f"Tape un numéro entre 0 et {len(noms)}.")


def _appareil(nom, canaux):
    """Numéro de l'appareil pour sounddevice (None = celui de Windows) et sa fréquence."""
    sd = engine.sd
    api = sd.default.hostapi
    num = next((i for i, d in enumerate(sd.query_devices()) if d["name"] == nom and d["hostapi"] == api and d[canaux] > 0), None) if nom else None
    infos = sd.query_devices(num, "input" if canaux == "max_input_channels" else "output")
    return num, int(infos["default_samplerate"])


def jouer_son(nom):
    num, freq = _appareil(nom, "max_output_channels")
    engine.sd.play(engine.make_chime(engine.REMINDER_CHIME_NOTES, freq), freq, device=num)
    engine.sd.wait()


def mesurer_micro(nom, secondes=4):
    """Volume le plus fort entendu (0 à 32767, moyenne sur 0,1 s). L'enregistrement reste en mémoire et il est oublié aussitôt."""
    import numpy as np
    num, freq = _appareil(nom, "max_input_channels")
    son = engine.sd.rec(int(secondes * freq), samplerate=freq, channels=1, dtype="int16", device=num)
    engine.sd.wait()
    son = son[:, 0].astype(np.float64)
    bloc = max(1, freq // 10)
    return max((float(np.sqrt(np.mean((b - b.mean()) ** 2))) for b in (son[i:i + bloc] for i in range(0, len(son), bloc))), default=0.0)


def configurer_audio():
    titre("2/3", "Micro et sortie audio")
    appareils = engine.list_audio_devices()
    prefs = engine.load_prefs()
    actuel = prefs.get("audio") if isinstance(prefs.get("audio"), dict) else {}
    if not appareils["input"]: attention("Aucun micro trouvé : Athena marchera en mode écrit. Branche un micro, puis relance Configurer.bat.")
    if not appareils["output"]: attention("Aucune sortie audio trouvée.")
    if not appareils["input"] and not appareils["output"]: return "", ""
    sortie, micro = str(actuel.get("output") or ""), str(actuel.get("input") or "")
    while appareils["output"]:
        sortie = choisir_appareil("Sortie audio (là où Athena parle)", appareils["output"], appareils["default_output"], sortie)
        if not oui_non("Jouer un petit son pour vérifier ?", True): break
        try: jouer_son(sortie)
        except Exception as e: attention(f"impossible de jouer un son sur cette sortie ({type(e).__name__})")
        if oui_non("L'as-tu entendu ?", True): break
    while appareils["input"]:
        micro = choisir_appareil("Micro", appareils["input"], appareils["default_input"], micro)
        if not oui_non("Tester le micro 4 secondes (rien n'est gardé) ?", True): break
        print(f"  {teinte('● Parle maintenant…', ORANGE, GRAS)}")
        try: volume = mesurer_micro(micro)
        except Exception as e:
            attention(f"impossible d'écouter ce micro ({type(e).__name__})"); volume = None
        if volume is not None:
            plein = min(20, round(20 * (max(volume, 1) / 3000) ** 0.5))      # racine : une voix normale remplit déjà une bonne partie de la barre
            print(f"  Volume  {teinte('█' * plein, VERT if volume >= 300 else JAUNE)}{teinte('░' * (20 - plein), GRIS)}")
            if volume < 30: attention("Je n'entends rien : micro coupé, ou accès refusé (Paramètres Windows > Confidentialité > Microphone).")
            elif volume < 300: attention("Je t'entends, mais faiblement : rapproche-toi, ou monte le volume du micro dans Windows.")
            else: ok("Je t'entends bien.")
        if not oui_non("Choisir un autre micro ?", volume is None or volume < 30): break
    if engine.save_prefs({**prefs, "audio": {**actuel, "input": micro, "output": sortie, "confirmed": True}}):   # les volumes réglés (gains) sont gardés
        return micro or "celui de Windows", sortie or "celle de Windows"
    attention("le choix n'a pas pu être enregistré")
    return "non enregistré", "non enregistrée"


# ------------------------------------------------------------------ messagerie
def adresse_web(saisie):
    """Adresse de webmail complète (https:// ajouté au besoin), ou "" si elle n'est pas valide."""
    s = saisie.strip()
    if "://" not in s: s = "https://" + s
    u = urlparse(s)
    ok_ = u.scheme in ("http", "https") and u.hostname and "." in u.hostname and " " not in s and not (u.username or u.password) and len(s) <= 300
    return s if ok_ else ""


def nom_messagerie(choix):
    """Ce que le bouton ouvrira avec ce réglage, en clair."""
    reglages = engine.config                          # le réglage est lu dans config.py par mails.mail_targets
    ancien = reglages.MAIL_APP
    reglages.MAIL_APP = choix
    try: cibles = engine.mail_targets()
    finally: reglages.MAIL_APP = ancien
    if not cibles: return "aucun bouton"
    if cibles[0]["kind"] == "web": return "navigateur (" + ", ".join(c["name"] for c in cibles) + ")"
    return cibles[0]["name"]


def configurer_webmail():
    """Adresse web de chaque boîte déclarée (devinée pour Gmail, Outlook.com, Yahoo, iCloud, Proton). Retourne le nombre de boîtes qui en ont une."""
    boites = sorted(engine.MAIL_ACCOUNTS.items(), key=lambda kv: (len(kv[0]), kv[0]))
    if not boites:
        info("Tu n'as pas encore de boîte mail dans config.toml : le bouton apparaîtra quand tu en auras ajouté une")
        info("(voir [mails.comptes.1] dans config.toml). Gmail, Outlook.com, Yahoo, iCloud et Proton sont reconnus tout seuls.")
        return 0
    avec = 0
    for cid, acc in boites:
        actuelle = engine.webmail_of(acc) or ""
        while True:
            rep = demander(f"Adresse web de « {acc['nom']} »", actuelle, f"[{actuelle}]" if actuelle else "(Entrée = aucune)")
            url = adresse_web(rep) if rep else ""
            if not rep or url: break
            info("Adresse non reconnue : par exemple https://webmail.exemple.fr")
        if url and url != str(acc.get("webmail") or "") and url != engine.webmail_of({**acc, "webmail": ""}):
            ecrire_config({"webmail": url}, f"mails.comptes.{cid}")
            acc["webmail"] = url                                     # pour le récapitulatif
        avec += bool(url)
    return avec


def configurer_messagerie():
    titre("3/3", "Messagerie")
    info("Après un résumé de tes mails, Athena affiche un bouton pour ouvrir ta messagerie.")
    actuel = str(tomllib.loads(lire_config()).get("mails", {}).get("messagerie") or "auto").strip()
    trouves = engine.installed_mail_apps()
    choix = [("auto", f"Automatique : {nom_messagerie('auto')}")]
    choix += [(cle, f"{nom}  {teinte('(trouvé sur ce PC)', GRIS)}") for cle, nom, _ in trouves]
    choix += [("web", "Dans le navigateur (webmail)"), ("aucun", "Aucun bouton"), ("autre", "Un autre logiciel : je donne le chemin de son .exe")]
    cles = [c for c, _ in choix]
    courant = actuel.lower() if actuel.lower() in cles else ("autre" if actuel.lower().endswith(".exe") else "auto")
    if not trouves: info("Aucun logiciel connu trouvé (Thunderbird, Outlook, eM Client, Mailbird).")
    print()
    for i, (cle, texte) in enumerate(choix):
        choisi = cle == courant
        print(f"    {teinte(str(i), ORANGE, GRAS)}  {teinte(texte, GRAS) if choisi else texte}" + (f"  {teinte('<- actuel', VERT)}" if choisi else ""))
    print()
    while True:
        rep = demander("Numéro", aide="(Entrée = garder l'actuel)")
        if not rep: cle = courant; break
        if rep.isascii() and rep.isdigit() and int(rep) < len(choix): cle = cles[int(rep)]; break
        info(f"Tape un numéro entre 0 et {len(choix) - 1}.")
    valeur = actuel if (cle == "autre" and not rep) else cle
    if cle == "autre" and rep:
        while True:
            chemin = demander("Chemin du .exe", aide="(clic droit sur le fichier > Copier en tant que chemin, puis colle ici ; Entrée = annuler)").strip('"')
            if not chemin: valeur = actuel; break
            if chemin.lower().endswith(".exe") and os.path.isfile(chemin): valeur = chemin; break
            info("Fichier introuvable, ou ce n'est pas un .exe.")
    if valeur.lower() != actuel.lower() or (cle == "autre" and valeur != actuel): ecrire_config({"messagerie": valeur}, "mails")
    if valeur in ("web", "auto") and (valeur == "web" or not trouves): configurer_webmail()
    return nom_messagerie(valeur)


# ------------------------------------------------------------------ programme
def deja_configure():
    prefs = engine.load_prefs().get("audio")
    return bool(isinstance(prefs, dict) and prefs.get("confirmed") and engine.search_mode())


def main(args):
    global engine
    if not (sys.stdin and sys.stdin.isatty()):
        print("Cet assistant pose des questions : lance Configurer.bat par un double-clic.")
        return 2
    if not os.path.exists(CONFIG): shutil.copyfile(EXEMPLE, CONFIG)
    try: lire = tomllib.loads(lire_config())
    except (OSError, ValueError) as e:
        print(f"config.toml est illisible ({e}). Corrige-le, puis relance Configurer.bat.")
        return 1
    del lire
    activer_couleurs()
    info("Chargement…")
    try:
        with contextlib.redirect_stdout(io.StringIO()): import engine as moteur
    except Exception as e:
        print(f"Athena n'est pas complètement installée ({type(e).__name__}: {e}). Relance Installer.bat.")
        return 1
    engine = moteur
    if "--installation" in args and deja_configure() and not oui_non("La recherche web, l'audio et la messagerie sont déjà réglés. Les revoir ?"): return 0
    cadre([("ATHENA", (ORANGE, GRAS)), ("Configuration : recherche web, audio et messagerie", ()), ("Entrée garde toujours la valeur actuelle", (GRIS,))])
    recherche = configurer_recherche()
    micro, sortie = configurer_audio()
    messagerie = configurer_messagerie()
    cadre([("C'est réglé", (VERT, GRAS)), (f"Recherche web   {recherche}", ()), (f"Micro           {micro or 'aucun'}", ()),
           (f"Sortie audio    {sortie or 'aucune'}", ()), (f"Messagerie      {messagerie}", ())], VERT)
    print()
    info("Si Athena est ouverte, ferme-la et relance-la.")
    info("Pour changer d'avis plus tard : double-clic sur Configurer.bat.")
    return 0


if __name__ == "__main__":
    try: sys.exit(main(sys.argv[1:]))
    except (KeyboardInterrupt, EOFError):
        print("\nInterrompu : ce qui était déjà validé est gardé. Tu peux reprendre avec Configurer.bat.")
        sys.exit(130)
