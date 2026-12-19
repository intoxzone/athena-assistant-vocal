"""Offres d'emploi d'Athena (lecture seule : Athena ne postule à rien) : reconnaître une demande (« cherche des offres d'emploi
de cariste », « des annonces de boulot à Lyon en CDI »), la découper (métier, contrat, ville), interroger Jooble (voir jooble.py)
ou, sans clé, la recherche web, et fabriquer les cartes « OFFRES ».

La mise en forme de la réponse reste dans engine.py (AssistantEngine._job_search). Les réglages viennent de config.py
(`config.JOB_CITY`, `config.JOOBLE_ACTIVE`...) et la clé de `config.get_secret`, lus au moment de l'appel.
"""
import re
import time
from urllib.parse import urlparse

import requests

import config
import jooble
import recherche

_URL_RE = re.compile(r'(https?://[^\s)\]>]+|www\.[^\s)\]>]+)')       # liens retirés des extraits (même motif qu'engine.py)


class JobError(Exception):
    """Recherche d'offres impossible : le message est affiché tel quel (jamais de clé secrète dedans)."""


_JOB_STRONG_RE = re.compile(r"\b(offres? d emplois?|offres? emplois?|annonces? d emplois?|annonces? emplois?|france travail|pole emploi)\b")
_JOB_NOUN_RE = re.compile(r"\b(emplois?|jobs?|boulots?|postes?|annonces?|offres?|recrutements?)\b")
_JOB_CUE_RE = re.compile(r"\b(cherch\w*|trouv\w*|recherch\w*|montr\w*|propos\w*|y a t il|existe|dispo\w*|quelles?|voir|vois)\b")
_JOB_SEEK_RE = re.compile(r"\b(cherch\w*|trouv\w*|recherch\w*|veux|voudrais|aimerais|besoin|y a)\b.*"
                          r"\b(?:(?:un|des|du|de|d|le|mon)\s+(?:job|jobs|boulot|boulots|taf|emploi|emplois|travail)|(?:job|jobs|boulot|boulots|taf)|"
                          r"(?:un|du|de|d)\s+poste)\b")
_JOB_WORD_RE = re.compile(r"\b(jobs?|boulots?|taf|emplois?)\b")
_JOB_NOT_RE = re.compile(r"\b(emploi du temps|(droit|code|contrat|temps|duree|conditions?|lieu|accident|inspection|medecine|loi|lois|"
                         r"charge|volume|organisation) (du|de|des|d) travail)\b")
_JOB_CONTRACTS = {"cdi": "CDI", "cdd": "CDD", "interim": "MIS", "saisonnier": "SAI", "saisonniere": "SAI"}
_CONTRACT_LABELS = {"CDI": "CDI", "CDD": "CDD", "MIS": "intérim", "SAI": "saisonnier"}       # code -> mot affiché et cherché
_CONTRACT_TYPE_RE = {"CDI": r"\bcdi\b", "CDD": r"\bcdd\b", "MIS": r"interim", "SAI": r"saison"}   # reconnaître le contrat d'une offre
_JOB_STOP = set("""cherche cherches chercher trouve trouves trouver recherche rechercher montre montres moi me des de du d l la le les un une
    offre offres emploi emplois annonce annonces job jobs boulot boulots poste postes recrutement recrutements france travail pole
    sur pres autour vers a au aux en dans pour avec et ou y il existe dispo disponible disponibles quelles quelle quels quel
    s il te plait stp peux tu pourrais voir vois propose proposes en cours actuellement environ rayon km kilometres secteur du coin
    je veux voudrais aimerais besoin qui sont mon ma mes ici chez taf ai suis fais faire ca cela quelque chose n importe lequel
    peu importe lequel nimporte quoi quoi apres moin moins svp""".split())
_JOB_PLACE_RE = re.compile(r"\b(?:a|au|aux|pres de|pres d|autour de|autour d|vers|sur|dans la region de)\s+([a-z][a-z' -]*)")
_JOB_PLACE_END = {"en", "avec", "pour", "dans", "et", "ou", "qui", "cdi", "cdd", "interim", "saisonnier", "sur", "de", "a"}


def is_job_request(text):
    """Vrai pour « cherche des offres d'emploi de cariste », « y a-t-il des annonces de boulot à Lyon ? »..."""
    t = " ".join(config.normalize_text(text).split())
    if len(t.split()) > 25: return False
    if _JOB_STRONG_RE.search(t): return True
    if _JOB_NOT_RE.search(t): return False                    # « droit du travail », « emploi du temps »...
    if _JOB_SEEK_RE.search(t): return True                    # « cherche un job », « je veux du travail », « j'ai besoin d'un boulot »
    if len(t.split()) <= 3 and _JOB_WORD_RE.search(t): return True    # phrase très courte mal transcrite : « Chershan Job », « un job », « job »
    return bool(_JOB_NOUN_RE.search(t) and _JOB_CUE_RE.search(t) and re.search(r"\b(emplois?|jobs?|boulots?|travail|postes?|recrutements?)\b", t))


def _lookup_commune(name):
    """Code INSEE d'une ville (API publique geo.api.gouv.fr, sans clé), ou None. Le nom doit correspondre exactement."""
    try:
        r = requests.get("https://geo.api.gouv.fr/communes", params={"nom": name, "fields": "nom,code", "boost": "population", "limit": 5},
                         timeout=min(config.JOB_TIMEOUT, 8))
        r.raise_for_status()
        want = " ".join(config.normalize_text(name).split())
        for c in r.json():
            if " ".join(config.normalize_text(c.get("nom", "")).split()) == want:
                return c["code"], c["nom"]
    except (requests.exceptions.RequestException, ValueError, KeyError):
        pass
    return None


def parse_job_request(text, extras=None):
    """Découpe la demande : (mots-clés, type de contrat, (code INSEE, nom) ou None si pas de ville dite, ville_non_trouvee).
    Une seule ville est cherchée : la première dite. Les suivantes (« à Lyon en CDI à Marseille ») ne deviennent pas des mots-clés ;
    si `extras` est une liste, leur nom y est ajouté (pour le dire dans la réponse)."""
    t = " ".join(config.normalize_text(text).split())
    contract = next((code for w, code in _JOB_CONTRACTS.items() if re.search(rf"\b{w}\b", t)), None)
    place, missing = None, None
    pos, i, seen = 0, -1, False                                  # seen : une ville a déjà été prise (la première vraie ville dite)
    while (m := _JOB_PLACE_RE.search(t, pos)) and i < 5:       # le motif avale la fin de la phrase : on recherche après chaque ville
        i += 1; pos = m.start() + 1
        words = []
        for w in m.group(1).split():
            if w in _JOB_PLACE_END: break
            words.append(w)
        cand = " ".join(words[:3]).strip(" -'")
        if not cand: continue
        not_place = cand in _JOB_STOP or cand in ("temps plein", "temps partiel", "mi temps", "plein temps")
        if not not_place and not seen:
            seen = True
            place = _lookup_commune(cand)
            if place is None: missing = cand
        elif not not_place and extras is not None:
            extras.append(cand)
        # la ville (reconnue ou non) ne fait pas partie des mots-clés du métier
        t = t[:m.start()] + " " + t[m.start() + m.group(0).index(m.group(1)) + len(" ".join(words[:3])):]
        pos = m.start()
    kw = [w for w in re.split(r"[^a-z0-9+#]+", t) if w and w not in _JOB_STOP and w not in _JOB_CONTRACTS and len(w) > 1]
    return " ".join(kw[:4]), contract, place, missing


def contract_label(code):
    """« MIS » -> « intérim » (mot affiché et ajouté aux mots cherchés) ; None -> ""."""
    return _CONTRACT_LABELS.get(code or "", code or "")


def contract_matches(code, offer_type):
    """Faux seulement si le type de l'offre (« CDD », « Intérimaire »...) est clairement UN AUTRE contrat que celui demandé.
    Un type vide ou sans contrat (« Temps plein ») est gardé : on ne sait pas."""
    if not code: return True
    t = config.normalize_text(offer_type or "")
    if re.search(_CONTRACT_TYPE_RE.get(code, r"$^"), t): return True
    return not any(re.search(rx, t) for rx in _CONTRACT_TYPE_RE.values())


_jooble_pause = {"until": 0.0, "why": ""}           # Jooble mis de côté après une clé refusée (24 h) ou la limite du jour (jusqu'à minuit UTC)


def jooble_available():
    """Vrai si Jooble peut servir : réglage [emploi] jooble, clé ATHENA_JOOBLE_KEY définie, pas en pause."""
    return bool(config.JOOBLE_ACTIVE and config.get_secret(config.JOOBLE_KEY_ENV) and time.time() >= _jooble_pause["until"])


def _jooble_fail(err):
    """Met Jooble en pause après une erreur : clé refusée 24 h, limite du jour jusqu'à minuit (UTC), autre erreur 5 min."""
    now = time.time()
    if err.fatal: until = now + 24 * 3600
    elif err.quota: until = (now // 86400 + 1) * 86400 + 60          # minuit UTC suivant (+ 1 min de marge)
    else: until = now + 300
    _jooble_pause.update(until=until, why=str(err))


def fetch_jooble(keywords, city, contract=None, limit=None):
    """Offres de Jooble pour « mots-clés » + contrat autour de la ville, les plus récentes d'abord. Lève jooble.JoobleError (et met en pause)."""
    limit = limit or config.JOB_MAX
    words = " ".join(x for x in (keywords, contract_label(contract)) if x)       # Jooble n'a pas de filtre « contrat » : le mot est cherché
    try:
        jobs = jooble.search(config.get_secret(config.JOOBLE_KEY_ENV), words, city, config.JOB_RADIUS, count=20, timeout=config.JOB_TIMEOUT)
    except jooble.JoobleError as e:
        _jooble_fail(e); raise
    jobs = [j for j in jobs if contract_matches(contract, j["type"])]
    jobs.sort(key=lambda j: j["date"], reverse=True)                     # tri stable : à date égale, l'ordre de Jooble est gardé
    return jobs[:limit]


_REF_CODE_RE = re.compile(r"^(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{5,9}$")     # référence d'annonce du genre « 216CKHV »


def clean_offer_title(title, site=""):
    """« Offre d'emploi Manutentionnaire (H/F) - 24 - Périgueux - 216CKHV » → ('Manutentionnaire (H/F)', 'Périgueux').
    Si le nom du site (« Indeed » pour fr.indeed.com) termine le titre, il est retiré."""
    t = re.sub(r"^\s*offres?\s+d['’]emploi\s*[:\-–]?\s*", "", title, flags=re.I).strip() or title
    parts = [p.strip() for p in re.split(r"\s+[-–|]\s+", t) if p.strip()]
    host = re.sub(r"[^a-z0-9]", "", site.lower())
    parts = [p for p in parts if not re.fullmatch(r"\d{2,3}", p) and not _REF_CODE_RE.match(p)    # numéro de département, référence
             and not (host and len(re.sub(r"[^a-z0-9]", "", p.lower())) >= 4 and re.sub(r"[^a-z0-9]", "", p.lower()) in host)]   # nom du site
    if not parts: return title[:120], ""
    return parts[0][:120], " · ".join(p.title() if p.isupper() else p for p in parts[1:3])[:80]


def short_text(text, limit=220):
    """Texte coupé proprement (à un mot) avec « … »."""
    text = " ".join(str(text or "").split())
    if len(text) <= limit: return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-–") + "…"


def offer_card(title, subtitle, snippet, url):
    """Une offre telle que l'interface l'affiche (carte)."""
    return {"title": title, "url": url, "kind": "offre", "subtitle": subtitle, "snippet": snippet}


def _mentions_city(res, city):
    """Vrai si le titre, l'extrait ou l'adresse du résultat parle de la ville (sans accent ni majuscule)."""
    hay = " ".join(config.normalize_text(str(res.get(k) or "")) for k in ("title", "content", "url"))
    return " ".join(config.normalize_text(city).split()) in " ".join(hay.split())


def search_jobs_web(keywords, city, contract=None, limit=None):
    """Recherche web des offres (sans clé Jooble, ou si Jooble est indisponible) : sites d'emploi connus d'abord.
    Retourne [{title, site, snippet, url}]. Les liens renvoient souvent vers une page de résultats d'un site d'emploi."""
    limit = limit or config.JOB_MAX
    password = config.get_secret("ATHENA_SEARX_PASSWORD")
    mode = recherche.search_mode(mixed=False)                           # offres d'emploi : un seul fournisseur (il faut des pages de résultats, pas un mélange)
    if not mode: raise JobError(recherche.search_not_configured_text())
    q = " ".join(x for x in ("offres emploi", keywords, contract_label(contract), f'"{city}"') if x)       # ville entre guillemets : le moteur doit la trouver
    raw = []
    for page in (1, 2):                                       # une 2e page si la 1re ne suffit pas (le filtre « ville » écarte beaucoup)
        if mode != "searxng":                                 # sans SearXNG : Brave en direct (20 résultats par page), Tavily en secours
            data = recherche.direct_data(q, "month", 20, page)
            raw += recherche.clean_results(data["results"])
            failed = recherche.searx_failed_engines(data)
            if page == 1 and failed:
                raise JobError(f"la recherche web est en panne (moteurs sans réponse : {recherche.searx_failed_text(failed, True)})")
            if not data["results"] or sum(1 for res in raw if _mentions_city(res, city)) >= limit: break
            continue
        try:
            r = requests.get(config.SEARX_URL, params={"q": q, "format": "json", "time_range": "month", "pageno": page, **recherche.searx_extra_params()}, timeout=10,
                             auth=(recherche.searx_user(), password))
            r.raise_for_status()
            data = r.json()
            recherche.note_searx_response(data)                              # compteur de recherches Brave (affiché en haut)
            raw += recherche.clean_results(data.get("results", []))
        except (requests.exceptions.RequestException, ValueError):
            if page == 1: raise JobError("la recherche web est injoignable")
            break
        failed = recherche.searx_failed_engines(data)
        if page == 1 and failed:        # aucun résultat ET des moteurs sans réponse : une panne, pas « aucune offre »
            raise JobError(f"la recherche web est en panne (moteurs sans réponse : {recherche.searx_failed_text(failed)})")
        if sum(1 for res in raw if _mentions_city(res, city)) >= limit: break
    sites = [s.lower() for s in config.JOB_SITES]
    pref, other = [], []
    for res in raw:
        if not _mentions_city(res, city): continue            # « la ville même » : on garde seulement ce qui parle de la ville
        url = (res.get("url") or "").strip()
        if not url.lower().startswith(("http://", "https://")) or any(x["url"] == url for x in pref + other): continue
        host = (urlparse(url).hostname or "").lower()
        item = {"title": " ".join(str(res.get("title") or url).split())[:120], "site": host.removeprefix("www."), "url": url,
                "snippet": " ".join(_URL_RE.sub("", str(res.get("content") or "")).split())[:config.SEARCH_SNIPPET_CHARS]}
        if any(host == s or host.endswith("." + s) for s in sites): pref.append(item)
        elif re.search(r"emploi|job|recrut|career|carriere|interim|offre", host): other.append(item)     # autre site d'emploi probable
    return (pref + other)[:limit]
