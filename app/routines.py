"""Routines personnalisables d'Athena (« routine du matin », « routine du soir »...).

Ni réseau, ni modèle, ni interface. Il décrit les types de parties, vérifie une liste de routines,
la lit et l'écrit dans la base athena.db (espace « routines » de db.py ; l'ancien routines.json est importé une fois,
puis renommé en .json.migre), et trouve la routine demandée dans un message.
Sans routines dans la base (première ouverture d'Athena), le moteur y écrit une routine d'exemple (example_routines) :
une routine ordinaire, que l'utilisateur modifie ou supprime comme les siennes.
"""
import json
import os
import re
import unicodedata
import uuid

import db

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "routines.json")
VERSION = 1
MAX_ROUTINES = 6
MAX_PARTS = 12
MAX_ACTU = 6               # chaque actualité = une recherche web (quota Brave / Tavily)
MAX_PHRASES = 6
PHRASE_MIN_WORDS, PHRASE_MAX_WORDS = 2, 8
EXTRA_WORDS = 6            # mots tolérés autour de la phrase (« Athena, lance ma routine du soir s'il te plaît »)

DAYS = [("aujourdhui", "Aujourd'hui"), ("demain", "Demain")]
PERIODS = [("jour", "Du jour (sinon de la semaine)"), ("semaine", "De la semaine (sinon du mois)"), ("mois", "Du mois")]
PERIOD_RANGES = {"jour": ["day", "week"], "semaine": ["week", "month"], "mois": ["month"]}
MAX_SITES = 8
# Longueur du résumé d'une actualité (à l'écran ; à voix haute : toujours les 2 premières phrases).
# « normale » = le réglage [routine] phrases_actu de config.toml (4 par défaut).
LENGTHS = [("normale", "Normale"), ("courte", "Courte (2 phrases)"), ("longue", "Longue (6 phrases)")]
LENGTH_SENTENCES = {"courte": 2, "longue": 6}

# type → (nom affiché, champs). Un champ : (clé, libellé, longueur max, obligatoire, choix ou None)
TYPES = {
    "meteo":   ("Météo", [("ville", "Ville (vide = ta ville)", 60, False, None)]),
    "agenda":  ("Agenda", [("jour", "Jour", 0, True, DAYS)]),
    "mails":   ("Mails non lus", []),
    "emploi":  ("Offres d'emploi", [("metier", "Métier (vide = toutes les offres)", 60, False, None)]),
    "actu":    ("Actualité", [("titre", "Titre", 60, True, None), ("recherche", "Recherche web", 150, True, None),
                              ("sites", "Sites où chercher (facultatif, séparés par des virgules)", 300, False, None), ("periode", "Période", 0, True, PERIODS),
                              ("longueur", "Longueur", 0, True, LENGTHS)]),
    "rappels": ("Rappels", [("jour", "Jour", 0, True, DAYS)]),
    "news_ia": ("News IA", []),
    "message": ("Message", [("titre", "Titre (facultatif)", 60, False, None), ("texte", "Texte", 400, True, None)]),
}
ICONS = {"meteo": "wb_sunny", "agenda": "event", "mails": "mail", "emploi": "work", "actu": "public",
         "rappels": "alarm", "news_ia": "auto_awesome", "message": "chat"}


class RoutineConfigError(Exception):
    pass


def norm(text):
    """Minuscules, sans accent ni ponctuation, espaces simples (même règle que le moteur)."""
    t = "".join(c for c in unicodedata.normalize("NFD", str(text)) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^\w\s]", " ", t).lower().split())


# Exemples affichés dans les champs vides d'une actualité : des sites qui vont
# avec le sujet tapé (titre ou recherche). Sans sujet, chaque actualité de la
# routine montre un thème différent. Ce ne sont que des suggestions.
THEMES = [
    (("astronom", "astrophys", "espace", "spatial", "planete", "galax", "etoile", "telescope", "cosmo"),
     "Astronomie", "astronomie astrophysique actualité", "cieletespace.fr, esa.int, nasa.gov"),
    (("rugby",), "Rugby", "résultats top 14 rugby", "rugbyrama.fr, lequipe.fr"),
    (("foot", "ligue 1", "ligue des champions", "mercato", "psg", "om"),
     "Football", "résultats ligue 1 football", "lequipe.fr, sofoot.com, footmercato.net"),
    (("formule 1", "f1", "moto gp", "motogp", "cyclisme", "tennis", "basket", "sport"),
     "Sport", "résultats sportifs du week-end", "lequipe.fr, eurosport.fr"),
    (("jeu video", "jeux video", "gaming", "playstation", "xbox", "nintendo", "steam"),
     "Jeux vidéo", "sorties jeux vidéo", "jeuxvideo.com, gamekult.com, gameblog.fr"),
    (("intelligence artificielle", "ia", "chatgpt", "llm"),
     "Intelligence artificielle", "actualité intelligence artificielle", "numerama.com, usine-digitale.fr, actuia.com"),
    (("tech", "informatique", "smartphone", "ordinateur", "carte graphique", "processeur", "linux", "windows"),
     "High-tech", "actualité high-tech", "numerama.com, frandroid.com, 01net.com"),
    (("cinema", "film", "serie", "netflix"),
     "Cinéma", "sorties cinéma de la semaine", "allocine.fr, premiere.fr, ecranlarge.com"),
    (("musique", "concert", "album"), "Musique", "nouveaux albums", "radiofrance.fr, lesinrocks.com"),
    (("econom", "bourse", "finance", "marche", "entreprise", "emploi"),
     "Économie", "actualité économique France", "lesechos.fr, latribune.fr, boursorama.com"),
    (("climat", "environnement", "ecolog", "biodiversite", "energie"),
     "Environnement", "actualité climat environnement", "reporterre.net, novethic.fr"),
    (("science", "recherche scientifique", "biolog", "physique", "chimie"),
     "Sciences", "découvertes scientifiques", "futura-sciences.com, sciencesetavenir.fr, cnrs.fr"),
    (("sante", "medecine", "medical"), "Santé", "actualité santé", "inserm.fr, sciencesetavenir.fr"),
    (("voiture", "automobile", "auto", "electrique"),
     "Automobile", "actualité automobile", "caradisiac.com, largus.fr"),
    (("cuisine", "recette", "gastronom"), "Cuisine", "recettes de saison", "marmiton.org, 750g.com"),
    (("histoire", "archeolog", "patrimoine"), "Histoire", "découvertes archéologiques", "historia.fr, geo.fr"),
    (("politique", "gouvernement", "elections", "presidentielle", "assemblee"),
     "Politique", "actualité politique France", "lemonde.fr, francetvinfo.fr, publicsenat.fr"),
    (("monde", "international", "europe", "guerre"),
     "Monde", "actualité internationale", "lemonde.fr, rfi.fr, france24.com"),
]
# Thèmes proposés, dans l'ordre, quand aucun sujet n'est encore tapé.
_START_THEMES = ("Astronomie", "Football", "Jeux vidéo", "Cinéma", "High-tech", "Économie")


def actu_examples(title="", query="", rank=0):
    """Exemples (titre, recherche, sites) pour les champs vides d'une actualité.
    Les sites suivent le sujet tapé ; sans sujet, le thème dépend du rang de
    l'actualité dans la routine, pour que deux actualités ne montrent pas la même chose."""
    typed = f" {norm(title)} {norm(query)} "
    if typed.strip():
        for keys, _t, _q, sites in THEMES:
            # Un mot court (« ia », « om », « f1 ») doit être un mot entier ;
            # un mot plus long peut commencer un mot (« astronom » → astronomie).
            if any((f" {k} " if len(k) <= 3 else f" {k}") in typed for k in keys):
                return None, None, sites
        return None, None, "lemonde.fr, francetvinfo.fr"
    name = _START_THEMES[rank % len(_START_THEMES)]
    for _k, t2, q2, sites in THEMES:
        if t2 == name:
            return t2, q2, sites
    return None, None, None


def new_id():
    return uuid.uuid4().hex[:10]


def new_part(kind):
    """Une partie vide (valeurs par défaut) du type donné."""
    part = {"type": kind}
    for key, _label, _n, _req, choices in TYPES[kind][1]:
        part[key] = choices[0][0] if choices else ""
    return part


def new_routine(existing=()):
    """Une routine neuve, avec un nom et une phrase qui ne sont pas déjà pris."""
    names = {norm(r.get("nom", "")) for r in existing}
    phrases = {p for r in existing for p in (norm(x) for x in r.get("phrases", []))}
    n = 1
    while True:
        nom = "Nouvelle routine" if n == 1 else f"Nouvelle routine {n}"
        phrase = "nouvelle routine" if n == 1 else f"nouvelle routine {n}"
        if norm(nom) not in names and norm(phrase) not in phrases: break
        n += 1
    return {"id": new_id(), "nom": nom, "phrases": [phrase], "parties": [new_part("meteo")]}


def example_routines():
    """Routine d'exemple écrite dans la base à la première ouverture d'Athena (une routine comme les autres)."""
    def actu(titre, recherche):
        part = new_part("actu")
        part.update(titre=titre, recherche=recherche, periode="jour", longueur="normale")
        return part
    parts = [new_part("meteo"), dict(new_part("agenda"), jour="aujourdhui"), new_part("mails"), new_part("emploi"),
             actu("Actualité politique en France", "actualité politique France aujourd'hui"),
             actu("Actualité dans le monde", "actualité internationale monde aujourd'hui")]
    return [{"id": "exemple-matin", "nom": "Routine du matin", "phrases": ["routine du matin", "routine matinale"], "parties": parts}]


_DOMAIN_RE = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}")


def parse_sites(text):
    """« https://www.cieletespace.fr/actu, esa.int » → (["cieletespace.fr", "esa.int"], [textes refusés]). Domaines seulement (le chemin est ignoré)."""
    good, bad = [], []
    for raw in re.split(r"[,;\s]+", str(text or "")):
        s = raw.strip().lower()
        if not s: continue
        s = re.sub(r"^[a-z]+://", "", s).split("/")[0].split("?")[0].split("#")[0].split(":")[0]
        if s.startswith("www."): s = s[4:]
        if _DOMAIN_RE.fullmatch(s):
            if s not in good: good.append(s)
        else: bad.append(raw.strip())
    return good, bad


def on_sites(url, sites):
    """Vrai si l'adresse est sur un des sites (le site lui-même ou un de ses sous-domaines)."""
    from urllib.parse import urlparse
    try: host = (urlparse(str(url)).hostname or "").lower()
    except ValueError: return False
    return any(host == d or host.endswith("." + d) for d in sites)


def _clean_text(value, limit):
    return " ".join(str(value).split())[:limit] if isinstance(value, (str, int, float)) else ""


def check(routines):
    """Vérifie et nettoie une liste de routines. Retourne (routines propres, erreurs en français). Une liste avec erreurs ne doit pas être enregistrée."""
    errors, clean, seen_names, seen_phrases = [], [], {}, {}
    if not isinstance(routines, list):
        return [], ["données de routines illisibles"]
    if len(routines) > MAX_ROUTINES:
        errors.append(f"{MAX_ROUTINES} routines au maximum")
    for r in routines[:MAX_ROUTINES]:
        if not isinstance(r, dict):
            errors.append("une routine est illisible"); continue
        nom = _clean_text(r.get("nom", ""), 40)
        label = f"« {nom} »" if nom else "une routine sans nom"
        if not nom: errors.append("chaque routine doit avoir un nom")
        elif norm(nom) in seen_names: errors.append(f"deux routines s'appellent {label}")
        seen_names[norm(nom)] = True
        phrases, raw, refused = [], r.get("phrases", []), False
        for p in (raw if isinstance(raw, list) else []):
            p = _clean_text(p, 80)
            if not p: continue
            words = norm(p).split()
            refused = True
            if len(words) < PHRASE_MIN_WORDS:
                errors.append(f"{label} : la phrase « {p} » est trop courte (au moins {PHRASE_MIN_WORDS} mots, pour éviter de lancer la routine par erreur)")
            elif len(words) > PHRASE_MAX_WORDS:
                errors.append(f"{label} : la phrase « {p} » est trop longue ({PHRASE_MAX_WORDS} mots au maximum)")
            elif norm(p) in seen_phrases:
                other = seen_phrases[norm(p)]
                errors.append(f"la phrase « {p} » est utilisée deux fois" + (f" (aussi dans « {other} »)" if other != nom else ""))
            else:
                refused = False
                seen_phrases[norm(p)] = nom
                phrases.append(p)
        if not phrases and not refused: errors.append(f"{label} : il faut au moins une phrase pour la lancer")
        if len(phrases) > MAX_PHRASES: errors.append(f"{label} : {MAX_PHRASES} phrases au maximum")
        parts, raw = [], r.get("parties", [])
        for part in (raw if isinstance(raw, list) else []):
            kind = part.get("type") if isinstance(part, dict) else None
            if kind not in TYPES:
                errors.append(f"{label} : une partie a un type inconnu"); continue
            cp = {"type": kind}
            for key, flabel, limit, required, choices in TYPES[kind][1]:
                if choices:
                    v = part.get(key)
                    cp[key] = v if v in [c[0] for c in choices] else choices[0][0]
                else:
                    cp[key] = _clean_text(part.get(key, ""), limit)
                    if required and not cp[key]:
                        errors.append(f"{label} : {TYPES[kind][0]} — le champ « {flabel} » est vide")
            if kind == "actu" and cp.get("sites"):
                good, bad = parse_sites(cp["sites"])
                if bad: errors.append(f"{label} : « {bad[0]} » n'est pas une adresse de site (exemple : nasa.gov)")
                if len(good) > MAX_SITES: errors.append(f"{label} : {MAX_SITES} sites au maximum par actualité")
                cp["sites"] = ", ".join(good)
            parts.append(cp)
        if not parts: errors.append(f"{label} : ajoute au moins une partie")
        if len(parts) > MAX_PARTS: errors.append(f"{label} : {MAX_PARTS} parties au maximum")
        if sum(p["type"] == "actu" for p in parts) > MAX_ACTU:
            errors.append(f"{label} : {MAX_ACTU} actualités au maximum (chacune coûte une recherche web)")
        rid = r.get("id") if isinstance(r.get("id"), str) and re.fullmatch(r"[\w-]{1,40}", r.get("id")) else new_id()
        clean.append({"id": rid, "nom": nom, "phrases": phrases[:MAX_PHRASES], "parties": parts[:MAX_PARTS]})
    ids = [r["id"] for r in clean]
    for r in clean:
        if ids.count(r["id"]) > 1: r["id"] = new_id(); ids = [x["id"] for x in clean]
    # dédoublonne les messages (même erreur signalée plusieurs fois)
    return clean, list(dict.fromkeys(errors))


NS, KEY = "routines", "liste"           # emplacement dans athena.db (table kv)
_cache = {"db": None, "data": None}       # dernières routines lues (la base ne change que par save)


def _valid(items):
    """Routines valides et sans conflit (les autres sont ignorées, avec une ligne dans le journal)."""
    good = []
    for r in items:
        one, errs = check([r])
        if errs: print(f"[Routines] une routine invalide est ignorée ({len(errs)} problème(s)).")
        else: good.append(one[0])
    _, errs = check(good)                 # doublons de noms ou de phrases entre routines
    if errs:
        print("[Routines] routines en conflit : seules les premières sont gardées.")
        kept, phrases, names = [], set(), set()
        for r in good:
            ps = {norm(p) for p in r["phrases"]}
            if norm(r["nom"]) in names or ps & phrases: continue
            kept.append(r); names.add(norm(r["nom"])); phrases |= ps
        good = kept
    return good


def _from_file(raw):
    """Ancien routines.json → liste à importer (forme inattendue : TypeError, le fichier est mis de côté en .bad)."""
    items = raw.get("routines") if isinstance(raw, dict) else None
    if not isinstance(items, list): raise TypeError("forme inattendue")
    return _valid(items)


def load(path=None):
    """Routines de la base : liste (vide si l'utilisateur les a toutes supprimées), ou None s'il n'y en a encore jamais eu
    (le moteur écrit alors la routine d'exemple). L'ancien fichier `path` (routines.json) est importé une fois ; abîmé,
    il est mis de côté (.bad). Base illisible : [] (rien n'est remplacé par l'exemple). Les routines invalides sont ignorées."""
    path = path or PATH
    if _cache["db"] == db.DB_PATH and _cache["data"] is not None:
        return [dict(r) for r in _cache["data"]]
    missing = object()
    try:
        db.migrate_json(NS, path, _from_file, lambda items: db.put(NS, KEY, items))
        raw = db.get(NS, KEY, missing)
    except db.Error as e:
        print(f"[Routines] lecture impossible ({e}) : aucune routine pour l'instant.")
        return []
    if raw is missing: return None
    if not isinstance(raw, list):
        print("[Routines] routines illisibles dans la base : aucune routine pour l'instant.")
        return []
    good = _valid(raw)
    _cache.update(db=db.DB_PATH, data=good)
    return [dict(r) for r in good]


def save(routines, path=None):
    """Vérifie puis enregistre dans la base (tout ou rien). Retourne la liste des erreurs (vide = enregistré).
    `path` (ancien routines.json) n'est plus écrit ; il est seulement importé avant, s'il existe encore."""
    clean, errors = check(routines)
    if errors: return errors                 # une liste vide est permise : « aucune routine »
    _cache.update(db=None, data=None)
    try:
        db.migrate_json(NS, path or PATH, _from_file, lambda items: db.put(NS, KEY, items))   # jamais écrasé par un import tardif
        db.put(NS, KEY, clean)
    except (db.Error, TypeError, ValueError) as e:
        return [f"enregistrement impossible ({e})"]
    return []


def exists_aside(path=None):
    """Vrai si un ancien routines.json abîmé a été mis de côté (.bad) : il y avait des routines, on n'écrit pas l'exemple."""
    return os.path.exists((path or PATH) + ".bad")


def find(routines, text):
    """La routine dont une phrase est dans le message (message court) ; la phrase la plus longue gagne. None sinon."""
    t = norm(text)
    words = len(t.split())
    best, best_len = None, 0
    for r in routines or []:
        for p in r.get("phrases", []):
            p = norm(p)
            n = len(p.split())
            if p and words <= n + EXTRA_WORDS and f" {p} " in f" {t} " and n > best_len:
                best, best_len = r, n
    return best


def opening(name):
    """Phrase dite au début (oral)."""
    n = " ".join(str(name).split())
    if norm(n).startswith("routine"): return f"C'est parti pour ta {n[0].lower() + n[1:]}."
    return f"C'est parti : {n}."


def closing(name):
    """Phrase dite à la fin (oral)."""
    t = norm(name)
    if "matin" in t: return "Voilà pour ce matin."
    if "soir" in t: return "Voilà pour ce soir."
    return "Voilà, c'est tout."
