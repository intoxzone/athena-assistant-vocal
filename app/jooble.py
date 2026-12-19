"""Jooble : offres d'emploi par l'API officielle (lecture seule : Athena ne postule à rien).

Clé gratuite, à demander sur https://fr.jooble.org/api/about, rangée dans la variable d'environnement ATHENA_JOOBLE_KEY (jamais dans un
fichier). Une clé vaut pour UN pays : une clé française s'utilise avec fr.jooble.org. Plan gratuit : 100 requêtes par jour et par clé,
remises à zéro à minuit (heure UTC). La clé fait partie de l'adresse appelée : elle n'apparaît JAMAIS dans un message d'erreur.
"""
import html
import re

API_URL = "https://fr.jooble.org/api/"
RADII = (0, 4, 8, 16, 26, 40, 80)                    # seuls rayons acceptés par Jooble (km)
_TAG_RE = re.compile(r"</?[a-zA-Z][^>]{0,200}>")


class JoobleError(Exception):
    """`fatal` : clé refusée (inutile de réessayer aujourd'hui) ; `quota` : limite du jour atteinte. Le message ne contient JAMAIS la clé."""
    def __init__(self, message, fatal=False, quota=False):
        super().__init__(message)
        self.fatal, self.quota = fatal, quota


def snap_radius(km):
    """Rayon accepté par Jooble le plus proche (à égalité, le plus petit) : 5 -> 4, 30 -> 26, 200 -> 80."""
    try: km = max(0, int(km))
    except (TypeError, ValueError): return 0
    return min(RADII, key=lambda r: (abs(r - km), r))


def clean(text):
    """Extrait de Jooble -> texte simple : balises (<b>...) retirées, entités (&nbsp;, &amp;) décodées, espaces unifiés."""
    t = _TAG_RE.sub(" ", str(text or ""))
    t = html.unescape(html.unescape(t)).replace("\xa0", " ")
    return " ".join(t.split())


def _job(raw):
    """Une offre de Jooble -> {title, company, place, snippet, salary, type, source, date (AAAA-MM-JJ), url}, ou None sans lien web."""
    if not isinstance(raw, dict): return None
    url = str(raw.get("link") or "").strip()
    if not url.lower().startswith(("http://", "https://")): return None
    date = str(raw.get("updated") or "")[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date): date = ""
    return {"title": clean(raw.get("title"))[:120] or "Offre sans titre", "company": clean(raw.get("company"))[:80],
            "place": clean(raw.get("location"))[:60], "snippet": clean(raw.get("snippet")), "salary": clean(raw.get("salary"))[:60],
            "type": clean(raw.get("type"))[:40], "source": clean(raw.get("source")).lower().removeprefix("www.")[:60], "date": date, "url": url}


def search(key, keywords, location, radius=0, count=20, page=1, http=None, timeout=15):
    """Offres trouvées par Jooble (dans l'ordre de Jooble). Lève JoobleError. 1 appel = 1 requête du quota du jour."""
    if not key: raise JoobleError("pas de clé Jooble", fatal=True)
    if http is None:
        import requests as http
    body = {"keywords": keywords or "", "location": location or "", "radius": str(snap_radius(radius)),
            "page": str(max(1, int(page))), "ResultOnPage": str(max(1, min(50, int(count))))}
    try:
        r = http.post(API_URL + key, json=body, headers={"Content-Type": "application/json"}, timeout=timeout)
    except Exception as e:                           # jamais str(e) : le message d'une erreur réseau contient l'adresse, donc la clé
        raise JoobleError(f"Jooble est injoignable ({type(e).__name__})")
    code = getattr(r, "status_code", 0)
    if code in (401, 403): raise JoobleError(f"clé Jooble refusée (HTTP {code})", fatal=True)
    if code == 404: raise JoobleError("adresse ou clé Jooble refusée (HTTP 404) : la clé doit venir de fr.jooble.org", fatal=True)
    if code == 429: raise JoobleError("limite du jour de Jooble atteinte (HTTP 429)", quota=True)
    if code != 200: raise JoobleError(f"Jooble a répondu une erreur (HTTP {code})")
    try: data = r.json()
    except Exception: raise JoobleError("réponse illisible de Jooble")
    raw = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(raw, list): raise JoobleError("réponse inattendue de Jooble")
    return [j for j in (_job(x) for x in raw) if j]
