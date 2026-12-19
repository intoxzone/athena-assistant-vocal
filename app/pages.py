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
    r"\bexpos[ée]s?\b|\bbiographie\b|\bdissertation\b|\bfiche (?:sur|de)\b|\bpr[ée]sentation (?:de|du|des|sur|d['’])|\bpr[ée]sente[- ]moi\b|"
    r"\bparle[- ]moi (?:de|du|des|d['’])|\braconte[- ]moi (?:l['’]histoire|la vie)|\bhistoire (?:de|du|des|d['’])|"
    r"\br[ée]sume[- ]moi (?:la vie|l['’]histoire)|\bqui (?:est|[ée]tait|fut|sont|[ée]taient)\b|\bc['’]est qui\b", re.I)
_DOC_STRICT_RE = re.compile(r"qui (?:est|[ée]tait|fut|sont|[ée]taient)|c['’]est qui", re.I)      # « qui est X » : l'article doit porter exactement le nom demandé
_DOC_FOLLOWUP_RE = re.compile(r"\b(?:developpe|developper|detaille|detailler|approfondis|rallonge|allonge|plus long|plus detaille|en detail|davantage|continue|lignes|paragraphes|pages|mots)\b")
_DOC_CUT_RE = re.compile(r"\s*(?:\b(?:en|sur|avec|d['’]environ|environ)\s+)?(?:\b(?:une?|\d+)\s+)?(?:\b(?:cinquantaine|vingtaine|trentaine|quinzaine|dizaine|centaine|\d+)\s+)?"
                         r"(?:de\s+)?\b(?:lignes?|pages?|mots?|phrases?|paragraphes?)\b.*$", re.I)
_DOC_POLITE_RE = re.compile(r"\s*,?\s*\b(?:s['’]il (?:te|vous) pla[iî]t|stp|svp|merci)\b.*$", re.I)
_DOC_BAD_START_RE = re.compile(r"^(?:ce|là|il|elle|ça|cela|moi|toi|tu|vous|ton|ta|tes|mon|ma|mes|athena|aténa)\b", re.I)
_DOC_ARTICLES = {"le", "la", "les", "l", "un", "une", "de", "du", "des", "d"}


def clean_doc_subject(rest):
    """Sujet d'un exposé, extrait de ce qui suit le déclencheur (« sur Charlemagne en une cinquantaine de lignes » → « Charlemagne »). None si douteux."""
    s = " ".join(str(rest).split())
    s = _DOC_POLITE_RE.sub("", s)
    s = _DOC_CUT_RE.sub("", s)
    s = re.sub(r"^[\s,:;\-–]*(?:ce que c['’]est que\s+)?(?:(?:sur|de|du|des|d['’]|à propos (?:de|du|des|d['’])|au sujet (?:de|du|des|d['’]))\s*)?", "", s, flags=re.I)
    s = s.strip(" \t?!.,;:»«\"'’-")
    words = config.normalize_text(s).split()
    if not 3 <= len(s) <= 80 or len(words) > 8 or all(w in _DOC_ARTICLES for w in words): return None
    if _DOC_BAD_START_RE.match(s): return None
    return s


def wiki_article(subject, strict=False):
    """Article Wikipédia (texte brut) le plus proche du sujet, ou None. Retourne {"title", "url", "text", "truncated"}.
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
        r2 = requests.get(api, params={"action": "query", "prop": "extracts|info", "explaintext": 1, "redirects": 1, "titles": title,
                                       "inprop": "url", "format": "json"}, headers=headers, timeout=DOC_TIMEOUT)
        r2.raise_for_status()
        page = next(iter((r2.json().get("query", {}).get("pages") or {}).values()), {})
        extract = str(page.get("extract") or "")
        if not extract or re.search(r"\b(?:peut|peuvent) désigner\b", extract[:400]): continue
        norm_title = " ".join(config.normalize_text(re.sub(r"\(.*?\)", "", page.get("title", title))).split())
        if strict:
            if not (norm_title == wanted or norm_title.startswith(wanted + " ") or wanted.startswith(norm_title + " ")): continue
        elif sig_words and not any(w in norm_title or w in " ".join(config.normalize_text(extract[:400]).split()) for w in sig_words):
            continue
        text = re.sub(r"^=+\s*(.*?)\s*=+\s*$", r"\1 :", extract, flags=re.M)         # « == Titre == » → « Titre : » (le modèle ne recopie pas les « == »)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        truncated = len(text) > config.DOC_MAX_CHARS
        if truncated:
            cut = text[:config.DOC_MAX_CHARS]
            end = cut.rfind(". ")
            text = cut[:end + 1] if end > config.DOC_MAX_CHARS * 0.6 else cut.rsplit(" ", 1)[0] + " …"
        url = str(page.get("fullurl") or f"https://{host}/wiki/{quote(page.get('title', title).replace(' ', '_'))}")
        return {"title": page.get("title", title), "url": url, "text": text, "truncated": truncated}
    return None
