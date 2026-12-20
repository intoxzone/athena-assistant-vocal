"""Lecture de pages web et d'articles Wikipédia (lecture seule) pour Athena.

1. Page web : « lis et résume cette page : https://… », le bouton « Lire » sous une source, « lis le premier lien », « résume les articles ».
   Garde-fous : http(s) seulement, adresses non publiques refusées (localhost, réseau privé, 169.254…) y compris à chaque redirection,
   5 redirections au plus, durée et taille limitées, texte coupé à `config.PAGE_MAX_CHARS`.
2. Wikipédia (mode « documentaire ») : trouver l'article d'un exposé ou d'un « qui est… », sauter les homonymies, rendre le texte brut.

Le texte lu est une DONNÉE (jamais des instructions) : c'est engine.py qui le passe au modèle avec cette consigne. Réglages lus en `config.X`.
"""
import ipaddress
import re
import socket
import time
import warnings
from urllib.parse import quote, urljoin, urlparse

import requests

import config


class PageError(Exception):
    """Page impossible à lire : le message est affiché tel quel à l'utilisateur."""


_PAGE_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
_READ_VERB_RE = re.compile(r"\b(lis|lire|ouvre|ouvrir|va voir|regarde|resume|resumer|consulte|consulter|detaille|analyse)\b")
_ORDINALS = {"premier": 1, "1er": 1, "1": 1, "deuxieme": 2, "second": 2, "seconde": 2, "2eme": 2, "2": 2,
             "troisieme": 3, "3eme": 3, "3": 3, "quatrieme": 4, "4eme": 4, "4": 4, "cinquieme": 5, "5eme": 5, "5": 5}
_ORD_RE = re.compile(r"\b(premier|1er|deuxieme|second|seconde|2eme|troisieme|3eme|quatrieme|4eme|cinquieme|5eme)\b.{0,20}\b(?:lien|resultat|source|site|page|article)\b"
                     r"|\b(?:lien|resultat|source|site|page|article) (?:numero |n )?([1-5])\b")


_SRC_VERB_RE = re.compile(r"\b(?:resume|resumer|lis|lire|ouvre|ouvrir|consulte|consulter|detaille|analyse|synthetise|parcours)\b")
_SRC_NOUN = r"(?:articles?|sources?|liens?|pages?|resultats?|sites?)"
_SRC_FILLER_RE = re.compile(r"\b(?:moi|nous|pour moi|s il te plait|s il vous plait|stp|svp|merci|aussi|maintenant|alors|donc|et)\b")
_SRC_ALL_RE = re.compile(r"^(?:tout|tous|toutes|le tout|l ensemble|les|les tous|les toutes|tout ca|tout cela)$")
_SRC_TARGET_RE = re.compile(rf"^(?:tous |toutes )?(?:les|ces|leurs|des|de ces) (?:\w+ ){{0,2}}{_SRC_NOUN}(?: \w+){{0,2}}$")
_SRC_EXCLUDE_RE = re.compile(r"\b(?:mail|mails|courriel|courriels|message|messages|document|fichier|pdf|agenda|rendez|rappel|rappels|minuteur|minuteurs|texte)\b")
_SRC_COUNTS = {"deux": 2, "2": 2, "trois": 3, "3": 3, "quatre": 4, "4": 4, "cinq": 5, "5": 5}


def sources_read_request(text, default_n):
    """« résume tout », « lis les articles », « résume les 2 premières sources » → nombre de sources à lire (default_n sans chiffre) ; sinon None.
    Message court seulement : « résume » seul, « lis l'article » ou « résume mes mails » ne passent pas ici."""
    t = " ".join(config.normalize_text(text).split())
    if not 1 <= len(t.split()) <= 12 or _SRC_EXCLUDE_RE.search(t): return None
    m = _SRC_VERB_RE.search(t)
    if not m: return None
    rest = " ".join(_SRC_FILLER_RE.sub(" ", t[m.end():]).split())
    if not rest or not (_SRC_ALL_RE.match(rest) or _SRC_TARGET_RE.match(rest)): return None
    for w in rest.split():
        if w in _SRC_COUNTS: return min(_SRC_COUNTS[w], max(default_n, 1))
    return default_n


def check_public_url(url):
    """Refuse tout sauf une adresse http(s) publique : pas de localhost, de réseau privé ni d'adresse interne
    (une page piégée ne doit pas pouvoir faire lire le PC, le routeur ou le serveur de l'utilisateur)."""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise PageError("adresse non valide (seuls les liens http et https sont acceptés)")
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError):
        raise PageError("site introuvable")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if getattr(ip, "ipv4_mapped", None): ip = ip.ipv4_mapped
        if not ip.is_global:
            raise PageError("adresse locale ou privée : lecture refusée par sécurité")


def fetch_page(url):
    """Télécharge une page (limites de durée et de taille) et en extrait le texte principal avec trafilatura.
    Retourne {"url", "title", "text", "truncated"}. Lève PageError avec un message en français."""
    try:
        with warnings.catch_warnings():
            # trafilatura essaie le support des proxys SOCKS d'urllib3 (PySocks absent) : avertissement sans effet,
            # Athena télécharge les pages elle-même avec requests.
            warnings.filterwarnings("ignore", message="SOCKS support in urllib3")
            import trafilatura
    except ImportError:
        raise PageError("le module trafilatura n'est pas installé (pip install trafilatura)")
    headers = {"User-Agent": "Mozilla/5.0 (compatible; AthenaAssistant/1.0)", "Accept": "text/html,text/plain;q=0.9",
               "Accept-Language": "fr,en;q=0.5"}
    data = b""
    try:
        for _ in range(5):                           # redirections suivies à la main : chaque étape est revérifiée
            check_public_url(url)
            with requests.get(url, headers=headers, timeout=(config.PAGE_TIMEOUT, config.PAGE_TIMEOUT), stream=True, allow_redirects=False) as r:
                if r.status_code in (301, 302, 303, 307, 308):
                    loc = r.headers.get("Location")
                    if not loc: raise PageError("redirection invalide")
                    url = urljoin(url, loc)
                    continue
                if r.status_code >= 400:
                    raise PageError(f"le site a répondu avec l'erreur {r.status_code}")
                ctype = r.headers.get("Content-Type", "").lower()
                if ctype and not any(t in ctype for t in ("text/html", "text/plain", "application/xhtml")):
                    raise PageError("ce lien n'est pas une page web lisible (PDF, image, fichier...)")
                deadline, limit = time.time() + config.PAGE_TIMEOUT * 2, config.PAGE_MAX_KB * 1024
                for chunk in r.iter_content(65536):
                    data += chunk
                    if len(data) >= limit or time.time() > deadline: break
            break
        else:
            raise PageError("trop de redirections")
    except requests.exceptions.Timeout:
        raise PageError("le site met trop de temps à répondre")
    except requests.exceptions.RequestException:
        raise PageError("le site est injoignable")

    text = trafilatura.extract(data, url=url, include_comments=False, include_tables=True) or ""
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise PageError("je n'ai trouvé aucun texte (le site demande peut-être JavaScript ou bloque les robots)")
    title = ""
    try:
        meta = trafilatura.extract_metadata(data)
        title = " ".join((meta.title or "").split()) if meta else ""
    except Exception:
        pass
    truncated = len(text) > config.PAGE_MAX_CHARS
    if truncated:
        text = text[:config.PAGE_MAX_CHARS].rsplit(" ", 1)[0] + " …"
    return {"url": url, "title": title or (urlparse(url).hostname or url), "text": text, "truncated": truncated}


# =====================================================================================
#  Mode « documentaire » : exposé, biographie, « qui est… » rédigés d'après un article Wikipédia LU en direct.
#  Un petit modèle (9 Md) invente du plausible quand il répond de mémoire sur un sujet de connaissance ; il résume bien un texte qu'on lui donne.
#  Déclenché par le code (pas par le modèle). Aucun article trouvé : on retombe sur le chemin normal (réponse de mémoire, avec sa mention).
# =====================================================================================
DOC_TIMEOUT = 10.0
_DOC_TRIGGER_RE = re.compile(
    r"\b[eé]xpos[ée]s?\b|\bbiographie\b|\bdissertation\b|\bfiche (?:sur|de)\b|\bpr[ée]sentation (?:de|du|des|sur|d['’])|\bpr[ée]sente[- ]moi\b|"
    r"\bparle[- ]moi (?:de|du|des|d['’])|\braconte[- ]moi (?:l['’]histoire|la vie)|\bhistoire (?:de|du|des|d['’])|"
    r"\br[ée]sume[- ]moi (?:la vie|l['’]histoire)|\bqui (?:est|[ée]tait|fut|sont|[ée]taient)\b|\bc['’]est qui\b", re.I)
_DOC_STRICT_RE = re.compile(r"qui (?:est|[ée]tait|fut|sont|[ée]taient)|c['’]est qui", re.I)      # « qui est X » : l'article doit porter exactement le nom demandé
_DOC_FOLLOWUP_RE = re.compile(r"\b(?:developpe|developper|detaille|detailler|approfondis|rallonge|allonge|plus long|plus detaille|en detail|davantage|continue|lignes|paragraphes|pages|mots)\b")
_DOC_CUT_RE = re.compile(r"\s*(?:\b(?:en|sur|avec|d['’]environ|environ)\s+)?(?:\b(?:une?|\d+)\s+)?(?:\b(?:cinquantaine|vingtaine|trentaine|quinzaine|dizaine|centaine|\d+)\s+)?"
                         r"(?:de\s+)?\b(?:lignes?|pages?|mots?|phrases?|paragraphes?)\b.*$", re.I)
_DOC_POLITE_RE = re.compile(r"\s*,?\s*\b(?:s['’]il (?:te|vous) pla[iî]t|stp|svp|merci)\b.*$", re.I)
_DOC_BAD_START_RE = re.compile(r"^(?:ce|là|il|elle|ça|cela|moi|toi|tu|vous|ton|ta|tes|mon|ma|mes|athena|aténa)\b", re.I)
_DOC_ARTICLES = {"le", "la", "les", "l", "un", "une", "de", "du", "des", "d"}
# Fin du sujet : ce qui suit est une consigne de forme (« Charlemagne avec une introduction, trois parties… »). Coupé à la 1re ponctuation
# (un point seulement après un mot d'au moins 2 lettres : « J. R. R. Tolkien » reste entier) ou au 1er mot qui annonce une consigne.
_DOC_STOP_RE = re.compile(
    r"(?:\s*[,;:(\[!?]|(?<=[^\W\d_]{2})\.(?=\s|$)|\s+(?:avec|pour|en insistant|en (?:\d+|deux|trois|quatre|cinq|six) (?:parties|points|axes|chapitres|sections|paragraphes)"
    r"|qui|dont|structur[ée]e?s?|organis[ée]e?s?|divis[ée]e?s?|d[ée]coup[ée]e?s?|incluant|comprenant|contenant|selon)\b).*$", re.I | re.S)


# Adjectifs placés juste après « exposé / biographie… » (« un exposé complet sur… ») : retirés avant de chercher le sujet.
_DOC_ADJ_RE = re.compile(r"^\s*(?:(?:tr[eè]s|bien|assez|plut[oô]t)\s+)?(?:complets?|compl[eè]tes?|d[ée]taill[ée]e?s?|approfondi(?:e|s|es)?|exhaustif|exhaustive|"
                         r"courte?s?|longu?e?s?|brefs?|br[eè]ves?|rapides?|simples?|pr[ée]cise?s?|r[ée]dig[ée]e?s?|structur[ée]e?s?|"
                         r"clairs?|claires?|petite?s?|grande?s?|vrai(?:e|s|es)?|bonne?s?)\b(?:\s*,?\s*(?:et\s+)?(?:compl[eè]te?s?|d[ée]taill[ée]e?s?|"
                         r"r[ée]dig[ée]e?s?|structur[ée]e?s?|pr[ée]cise?s?|clairs?|claires?))*\s*", re.I)


def clean_doc_subject(rest):
    """Sujet d'un exposé, extrait de ce qui suit le déclencheur (« sur Charlemagne en une cinquantaine de lignes » → « Charlemagne »). None si douteux."""
    s = " ".join(str(rest).split())
    s = _DOC_ADJ_RE.sub("", s)                         # « exposé complet sur X », « biographie détaillée de X » : l'adjectif n'est pas le sujet
    s = _DOC_STOP_RE.sub("", s)
    s = _DOC_POLITE_RE.sub("", s)
    s = _DOC_CUT_RE.sub("", s)
    s = re.sub(r"^[\s,:;\-–]*(?:ce que c['’]est que\s+)?(?:(?:sur|de|du|des|d['’]|à propos (?:de|du|des|d['’])|au sujet (?:de|du|des|d['’]))\s*)?", "", s, flags=re.I)
    s = s.strip(" \t?!.,;:»«\"'’-")
    words = config.normalize_text(s).split()
    if not 3 <= len(s) <= 80 or len(words) > 8 or all(w in _DOC_ARTICLES for w in words): return None
    if _DOC_BAD_START_RE.match(s): return None
    return s


# Sections de fin d'article sans intérêt pour un exposé (lecture complète) : retirées avec leurs sous-sections.
_ANNEX_TITLES = ("notes", "references", "bibliographie", "voir aussi", "liens externes", "annexes", "articles connexes", "galerie",
                 "dans les arts", "dans la culture", "culture populaire", "hommages", "documentaires", "filmographie", "discographie",
                 "liste des", "sources et bibliographie", "pour approfondir")


def _drop_annexes(extract):
    """Retire de l'article les sections de 1er niveau (« == Titre == ») listées dans _ANNEX_TITLES, sous-sections comprises."""
    parts = re.split(r"^(==[^=].*?[^=]==)\s*$", extract, flags=re.M)
    keep = [parts[0]]
    for i in range(1, len(parts) - 1, 2):
        title = " ".join(config.normalize_text(parts[i].strip("= ")).split())
        if any(title.startswith(a) for a in _ANNEX_TITLES): continue
        keep += [parts[i], parts[i + 1]]
    return "\n".join(keep)


_PLAN_PARTS_RE = re.compile(r"\bparties?\b[^(:\n.]{0,30}?[(:]\s*(.+?)\s*(?:\)|\.\s|\.$|$)", re.I | re.S)
_PLAN_COUNT_RE = re.compile(r"\b(\d|deux|trois|quatre|cinq|six)\s+parties\b", re.I)
_NUM_WORDS = {"deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6}


def parse_plan(text):
    """Plan d'exposé demandé : {"intro", "parts", "conclusion", "count"} (« une introduction, trois parties (le conquérant, l'empereur,
    le réformateur) et une conclusion »), ou None s'il n'y en a pas. `parts` : intitulés donnés (peut être vide), `count` : nombre annoncé."""
    s = " ".join(str(text).split())
    norm = config.normalize_text(s)
    intro, concl = bool(re.search(r"\bintroduction\b", norm)), bool(re.search(r"\bconclusion\b", norm))
    m = _PLAN_COUNT_RE.search(s)
    count = (int(m[1]) if m[1].isdigit() else _NUM_WORDS[m[1].lower()]) if m else 0
    parts = []
    pm = _PLAN_PARTS_RE.search(s)
    if pm:
        items = [x for x in re.split(r"\s*[,;]\s*", pm[1]) if x.strip()]
        if items and (len(items) < count or (not count and len(items) == 1)) and re.search(r"\s+et\s+", items[-1]):
            items[-1:] = re.split(r"\s+et\s+", items[-1], maxsplit=1)               # « a, b et c »
        for it in items:
            it = re.sub(r"^(?:et|puis|enfin)\s+", "", it.strip(), flags=re.I).strip(" «»\"'’.!?")
            if not it or re.search(r"\b(?:introduction|conclusion)\b", config.normalize_text(it)): continue
            if len(it) > 60 or len(it.split()) > 8: continue
            parts.append(it[0].upper() + it[1:])
        parts = parts[:6]
    if not parts and not intro and not concl and not count: return None
    return {"intro": intro, "parts": parts, "conclusion": concl, "count": count or len(parts)}


_FULL_WORDS_RE = re.compile(r"\b(?:complet|complete|detaille|detaillee|approfondi|approfondie|en detail|exhaustif|exhaustive|developpe|developpee)\b")
_LENGTH_RE = re.compile(r"\b(\d+|une? (?:cinquantaine|vingtaine|trentaine|quarantaine|quinzaine|dizaine|centaine))\s+(?:de\s+|d')?(lignes?|pages?|mots|paragraphes|phrases)\b")
_APPROX = {"dizaine": 10, "quinzaine": 15, "vingtaine": 20, "trentaine": 30, "quarantaine": 40, "cinquantaine": 50, "centaine": 100}
_LONG_FROM = {"ligne": 25, "page": 1, "mot": 250, "paragraphe": 5, "phrase": 20}       # longueurs à partir desquelles le début de l'article ne suffit pas


def wants_full_read(text):
    """Exposé « complet » demandé : un plan, une longue longueur (« 50 lignes », « 2 pages ») ou « complet / détaillé / approfondi ».
    L'article entier est alors lu (par morceaux). « en 10 lignes » reste rapide (début de l'article)."""
    if parse_plan(text) is not None: return True
    norm = " ".join(config.normalize_text(text).split())
    if _FULL_WORDS_RE.search(norm): return True
    for num, unit in _LENGTH_RE.findall(norm):
        n = int(num) if num.isdigit() else _APPROX[num.split()[-1]]
        if n >= _LONG_FROM[unit.rstrip("s")]: return True
    return False


def wiki_article(subject, strict=False, full=False):
    """Article Wikipédia (texte brut) le plus proche du sujet, ou None. Retourne {"title", "url", "text", "truncated", "full"}.
    full : l'article entier sans ses annexes (jusqu'à DOC_FULL_MAX_CHARS), à lire par morceaux ; sinon son début (DOC_MAX_CHARS).
    strict (« qui est X ») : le titre de l'article doit être le nom demandé. Sinon : un mot du sujet doit figurer dans le titre ou le début.
    Seul un site *.wikipedia.org est interrogé (l'adresse vient du réglage, mais on la revérifie)."""
    host = config.DOC_WIKI_HOST.strip().lower()
    if not re.fullmatch(r"[a-z]{2,3}(?:-[a-z]+)?\.wikipedia\.org", host): host = "fr.wikipedia.org"
    api = f"https://{host}/w/api.php"
    headers = {"User-Agent": "AthenaAssistant/1.0 (assistant vocal local, usage personnel)", "Accept": "application/json"}
    r = requests.get(api, params={"action": "query", "list": "search", "srsearch": subject, "srlimit": 3, "srprop": "", "format": "json"},
                     headers=headers, timeout=DOC_TIMEOUT)
    r.raise_for_status()
    wanted = re.sub(r"^(?:le|la|les|l|un|une)\s+", "", " ".join(config.normalize_text(subject).split()))
    sig_words = [w for w in wanted.split() if len(w) >= 4]
    for hit in (r.json().get("query", {}).get("search") or [])[:3]:
        title = str(hit.get("title") or "")
        if not title or "(homonymie)" in title: continue
        r2 = requests.get(api, params={"action": "query", "prop": "extracts|info|pageprops", "explaintext": 1, "redirects": 1, "titles": title,
                                       "inprop": "url", "ppprop": "wikibase_item", "format": "json"}, headers=headers, timeout=DOC_TIMEOUT)
        r2.raise_for_status()
        page = next(iter((r2.json().get("query", {}).get("pages") or {}).values()), {})
        extract = str(page.get("extract") or "")
        if not extract or re.search(r"\b(?:peut|peuvent) désigner\b", extract[:400]): continue
        norm_title = " ".join(config.normalize_text(re.sub(r"\(.*?\)", "", page.get("title", title))).split())
        if strict:
            if not (norm_title == wanted or norm_title.startswith(wanted + " ") or wanted.startswith(norm_title + " ")): continue
        elif sig_words and not any(w in norm_title or w in " ".join(config.normalize_text(extract[:400]).split()) for w in sig_words):
            continue
        if full: extract = _drop_annexes(extract)
        limit = config.DOC_FULL_MAX_CHARS if full else config.DOC_MAX_CHARS
        sections = _sections(extract, limit) if full else []
        text = re.sub(r"^=+\s*(.*?)\s*=+\s*$", r"\1 :", extract, flags=re.M)         # « == Titre == » → « Titre : » (le modèle ne recopie pas les « == »)
        text = re.sub(r"(?m)^[^\n]{1,80} :\n(?=\s*(?:[^\n]{1,80} :\n|$))", "", text)    # titres de sections vides
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        truncated = len(text) > limit
        if truncated:
            cut = text[:limit]
            end = cut.rfind(". ")
            text = cut[:end + 1] if end > limit * 0.6 else cut.rsplit(" ", 1)[0] + " …"
        url = str(page.get("fullurl") or f"https://{host}/wiki/{quote(page.get('title', title).replace(' ', '_'))}")
        qid = str((page.get("pageprops") or {}).get("wikibase_item") or "")
        return {"title": page.get("title", title), "url": url, "text": text, "truncated": truncated, "full": full,
                "sections": sections, "qid": qid if re.fullmatch(r"Q\d{1,12}", qid) else ""}
    return None


# ------------------------------------------------------------------ plan automatique d'un exposé complet (sections de l'article)
def _sections(extract, limit):
    """Sections de 1er niveau de l'article (« == Titre == ») avec leur taille et leurs sous-sections (« === … === »), en ne comptant que la
    partie de l'article qui sera lue (`limit` caractères). [{"title", "size", "children": [{"title", "size"}]}]"""
    out, pos = [], 0
    parts = re.split(r"^(==[^=].*?[^=]==)\s*$", extract, flags=re.M)
    pos = len(parts[0])
    for i in range(1, len(parts) - 1, 2):
        if pos >= limit: break
        body = parts[i + 1][:max(0, limit - pos)]
        pos += len(parts[i]) + len(parts[i + 1])
        sub = re.split(r"^(===[^=].*?[^=]===)\s*$", body, flags=re.M)
        children = [{"title": sub[k].strip("= ").strip(), "size": len(sub[k + 1].strip())} for k in range(1, len(sub) - 1, 2)]
        size = len(re.sub(r"^=+.*?=+\s*$", "", body, flags=re.M).strip())
        title = parts[i].strip("= ").strip()
        if title and size: out.append({"title": title, "size": size, "children": [c for c in children if c["title"] and c["size"]]})
    return out


def auto_plan(sections, count=None, max_parts=4):
    """Plan d'un exposé complet demandé sans intitulés : les plus grosses sections de l'article, dans l'ordre de l'article. Une section qui
    pèse plus de la moitié de l'article (souvent « Biographie ») est remplacée par ses sous-sections. Liste d'intitulés ([] si moins de 2)."""
    items = [dict(s) for s in (sections or []) if isinstance(s, dict) and s.get("title") and s.get("size")]
    total = sum(s["size"] for s in items)
    if not total: return []
    for _ in range(2):
        big = next((k for k, s in enumerate(items) if s["size"] > total / 2 and len(s.get("children") or []) >= 2), None)
        if big is None: break
        items[big:big + 1] = [dict(c, children=[]) for c in items[big]["children"]]
    n = max(2, min(int(count or max_parts), 6))
    keep = [s for s in items if s["size"] >= max(800, total * 0.04)]
    keep = sorted(sorted(keep, key=lambda s: -s["size"])[:n], key=lambda s: items.index(s))
    titles = []
    for s in keep:
        title = re.sub(r"\s+", " ", s["title"]).strip(" :.")[:90]
        if title and title not in titles: titles.append(title[0].upper() + title[1:])
    return titles if len(titles) >= 2 else []


# ------------------------------------------------------------------ fiche Wikidata : faits structurés (dates, lieux, noms) de l'article
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
_WD_MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
# (propriété, libellé, nombre maximal de valeurs). Naissance/mort sont assemblées avec leur lieu (P19, P20).
_WD_PROPS = [("P31", "Nature", 3), ("P27", "Nationalité", 3), ("P106", "Activité", 4), ("P413", "Poste", 2), ("P54", "Équipes", 8),
             ("P39", "Fonctions", 6), ("P97", "Titre", 3), ("P53", "Famille", 2), ("P22", "Père", 1), ("P25", "Mère", 1),
             ("P26", "Conjoint(s)", 6), ("P40", "Enfants", 8), ("P69", "Études", 4), ("P108", "Employeur", 4), ("P166", "Distinctions", 8),
             ("P800", "Œuvres notables", 5), ("P50", "Auteur", 3), ("P57", "Réalisation", 3), ("P175", "Interprète", 3), ("P577", "Publication", 1),
             ("P136", "Genre", 3), ("P495", "Pays d'origine", 2), ("P17", "Pays", 2), ("P131", "Localisation", 2), ("P36", "Capitale", 1),
             ("P571", "Création", 1), ("P576", "Disparition", 1), ("P580", "Début", 1), ("P582", "Fin", 1), ("P585", "Date", 1),
             ("P710", "Participants", 6), ("P61", "Découverte par", 2), ("P575", "Date de découverte", 1), ("P138", "Nommé d'après", 2),
             ("P1082", "Population", 1), ("P2046", "Superficie", 1), ("P2044", "Altitude", 1), ("P2067", "Masse", 1), ("P2120", "Rayon", 1),
             ("P2048", "Taille", 1)]
_WD_QUAL_DATES = ("P580", "P582", "P585")


def _wd_date(v):
    """Date Wikidata (« +1996-11-15T00:00:00Z », précision 11 = jour, 10 = mois, 9 = année, 8 = décennie, 7 = siècle) → texte français."""
    m = re.fullmatch(r"([+-])(\d+)-(\d\d)-(\d\d)T.*", str(v.get("time") or ""))
    if not m: return ""
    sign, y, mo, d = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))
    prec = int(v.get("precision") or 9)
    if prec < 7 or y > 100000: return ""                 # âge géologique (« il y a 4,5 milliards d'années ») : pas une date
    era = " av. J.-C." if sign == "-" else ""
    if prec <= 7: return f"{(y - 1) // 100 + 1}e siècle{era}"
    if prec == 8: return f"années {y // 10 * 10}{era}"
    if prec >= 10 and 1 <= mo <= 12:
        if prec >= 11 and d: return f"{'1er' if d == 1 else d} {_WD_MONTHS[mo - 1]} {y}{era}"
        return f"{_WD_MONTHS[mo - 1]} {y}{era}"
    return f"{y}{era}"


def _wd_year(v):
    m = re.fullmatch(r"([+-])(\d+)-.*", str((v or {}).get("time") or ""))
    return (("-" if m.group(1) == "-" else "") + str(int(m.group(2)))) if m else ""


def _wd_amount(v):
    try: x = float(v.get("amount"))
    except (TypeError, ValueError): return ""
    s = f"{x:,.3f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")
    return s


def _wd_statements(claims, prop):
    """Valeurs d'une propriété : les préférées si elles existent, sinon les normales (jamais les dépréciées)."""
    st = [s for s in (claims.get(prop) or []) if isinstance(s, dict) and s.get("rank") != "deprecated"
          and (s.get("mainsnak") or {}).get("snaktype") == "value"]
    pref = [s for s in st if s.get("rank") == "preferred"]
    return pref or st


def wikidata_facts(qid, max_chars=1500):
    """Fiche de faits structurés de l'élément Wikidata `qid` (lecture seule, www.wikidata.org seulement, deux requêtes).
    Retourne une liste de lignes « Libellé : valeur » ([] si rien). Lève requests.RequestException / ValueError en cas de panne."""
    if not re.fullmatch(r"Q\d{1,12}", str(qid or "")): return []
    headers = {"User-Agent": "AthenaAssistant/1.0 (assistant vocal local, usage personnel)", "Accept": "application/json"}
    r = requests.get(WIKIDATA_API, params={"action": "wbgetentities", "ids": qid, "props": "claims|descriptions", "languages": "fr",
                                           "format": "json"}, headers=headers, timeout=DOC_TIMEOUT)
    r.raise_for_status()
    ent = (r.json().get("entities") or {}).get(qid) or {}
    claims = ent.get("claims") or {}
    if not claims: return []

    def item_id(s):
        v = ((s.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        return v.get("id") if isinstance(v, dict) and re.fullmatch(r"Q\d{1,12}", str(v.get("id") or "")) else None

    def unit_id(s):
        v = ((s.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        m = re.search(r"/(Q\d{1,12})$", str(v.get("unit") or "")) if isinstance(v, dict) else None
        return m.group(1) if m else None

    wanted = {"P19": 2, "P20": 2, **{p: n for p, _, n in _WD_PROPS}}
    ids = []
    for prop, n in wanted.items():
        for s in _wd_statements(claims, prop)[:n]:
            for q in (item_id(s), unit_id(s)):
                if q and q not in ids: ids.append(q)
    labels = {}
    for k in range(0, min(len(ids), 100), 50):
        r2 = requests.get(WIKIDATA_API, params={"action": "wbgetentities", "ids": "|".join(ids[k:k + 50]), "props": "labels",
                                                "languages": "fr|en", "format": "json"}, headers=headers, timeout=DOC_TIMEOUT)
        r2.raise_for_status()
        for q, e in (r2.json().get("entities") or {}).items():
            lab = (e.get("labels") or {}).get("fr") or (e.get("labels") or {}).get("en") or {}
            if lab.get("value"): labels[q] = " ".join(re.sub(r"[\u200e\u200f\u202a-\u202e]", "", str(lab["value"])).split())[:80]

    def value(s):
        v = ((s.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(v, dict) and "time" in v: txt = _wd_date(v)
        elif isinstance(v, dict) and "amount" in v:
            txt = _wd_amount(v)
            if txt and unit_id(s) and labels.get(unit_id(s)): txt += " " + labels[unit_id(s)]
        elif item_id(s): txt = labels.get(item_id(s), "")
        elif isinstance(v, str): txt = " ".join(v.split())[:80]
        else: txt = ""
        if not txt: return ""
        q = s.get("qualifiers") or {}
        years = {p: _wd_year(((q.get(p) or [{}])[0].get("datavalue") or {}).get("value")) for p in _WD_QUAL_DATES}
        if years["P580"] or years["P582"]: txt += f" ({years['P580']}–{years['P582']})"
        elif years["P585"]: txt += f" ({years['P585']})"
        return txt

    def joined(prop, n, sep=", "):
        vals = []
        for s in _wd_statements(claims, prop)[:n]:
            x = value(s)
            if x and x not in vals: vals.append(x)
        return sep.join(vals)

    facts = []
    desc = ((ent.get("descriptions") or {}).get("fr") or {}).get("value")
    if desc: facts.append(f"Description : {' '.join(str(desc).split())[:150]}")
    for prop, place, label in (("P569", "P19", "Naissance"), ("P570", "P20", "Mort")):
        when, where = joined(prop, 3, " ou "), joined(place, 2, " ou ")
        if when or where: facts.append(f"{label} : " + " à ".join(x for x in (when, where) if x))
    for prop, label, n in _WD_PROPS:
        if prop == "P31" and [item_id(s) for s in _wd_statements(claims, "P31")] == ["Q5"]: continue      # « être humain » : évident
        x = joined(prop, n)
        if x: facts.append(f"{label} : {x}")
    out, size = [], 0
    for f in facts:
        if size + len(f) > max_chars: break
        out.append(f); size += len(f) + 1
    return out
