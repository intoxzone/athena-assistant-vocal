"""Brave Search : recherche web directe, SANS SearXNG (API officielle ; clé de RECHERCHE dans la variable d'environnement ATHENA_BRAVE_KEY).

Ce n'est PAS la clé d'administration (ATHENA_BRAVE_ADMIN_KEY, lecture seule de l'usage) : c'est la clé qui permet de lancer des recherches.
Les résultats sont rendus sous la même forme que ceux de SearXNG ({"title", "url", "content", "engines"}) : le reste d'Athena n'a rien à savoir
de la façon dont ils ont été trouvés. Chaque requête réussie consomme 1 crédit du quota mensuel de Brave. Aucun message d'erreur ne contient la clé.

Débit : Brave limite le nombre de requêtes PAR SECONDE (selon le plan). Les recherches sont donc espacées d'au moins `MIN_INTERVAL` secondes
(la routine du matin en lance deux en parallèle), et une réponse « trop vite » (HTTP 429) est retentée une fois après le délai indiqué par Brave.
"""
import threading
import time

SEARCH_URL = "https://api.search.brave.com/res/v1/web/search"
MIN_INTERVAL = 1.1                                  # secondes entre deux requêtes (plan gratuit : 1 requête par seconde)
FRESHNESS = {"day": "pd", "week": "pw", "month": "pm", "year": "py"}      # période demandée -> paramètre `freshness` de Brave

_gate = threading.Lock()                            # une seule requête à la fois : l'espacement ci-dessus est ainsi garanti entre threads
_last = 0.0                                         # heure (monotone) de la dernière requête envoyée


class BraveError(Exception):
    """`fatal` : clé ou abonnement refusé (inutile de réessayer) ; `quota` : quota ou crédits épuisés ; `retry_after` : secondes à attendre.
    Sans aucun de ces trois : erreur ponctuelle (requête refusée, réseau, réponse illisible). Le message ne contient JAMAIS la clé."""
    def __init__(self, message, fatal=False, quota=False, retry_after=None):
        super().__init__(message)
        self.fatal, self.quota, self.retry_after = fatal, quota, retry_after


def _body_code(r):
    """Code d'erreur donné par Brave dans le corps de la réponse (SUBSCRIPTION_TOKEN_INVALID, RATE_LIMITED, QUOTA_LIMITED...), en majuscules, ou ''."""
    try: body = r.json()
    except Exception: return ""
    text = str(body)[:600].upper() if body is not None else ""
    for code in ("SUBSCRIPTION_TOKEN_INVALID", "SUBSCRIPTION_NOT_FOUND", "QUOTA_LIMITED", "RATE_LIMITED", "CREDIT_EXHAUSTED", "USAGE_LIMIT_EXCEEDED",
                 "RESOURCE_NOT_ALLOWED", "OPTION_NOT_IN_PLAN"):
        if code in text: return code
    return ""


def _first_number(value, default):
    """« 1, 1419704 » -> 1 (en-têtes de débit : la valeur « par seconde » vient en premier)."""
    try: return float(str(value).split(",")[0].strip())
    except (TypeError, ValueError): return default


def _raise_for(r):
    """Transforme une réponse d'erreur en BraveError. Retourne seulement si le code est 200."""
    code = getattr(r, "status_code", 0)
    if code == 200: return
    why = _body_code(r)
    if code in (401, 403) or why in ("SUBSCRIPTION_TOKEN_INVALID", "SUBSCRIPTION_NOT_FOUND", "RESOURCE_NOT_ALLOWED", "OPTION_NOT_IN_PLAN") or code == 404:
        raise BraveError(f"clé ou abonnement Brave refusé (HTTP {code})", fatal=True)
    if code == 402 or why in ("CREDIT_EXHAUSTED", "USAGE_LIMIT_EXCEEDED", "QUOTA_LIMITED"):
        raise BraveError(f"quota ou crédits Brave épuisés (HTTP {code})", quota=True)
    if code == 429:
        raise BraveError("Brave : trop de requêtes à la seconde (HTTP 429)", retry_after=60)
    if code == 422: raise BraveError("requête refusée par Brave (HTTP 422)")
    if code >= 500: raise BraveError(f"Brave indisponible (HTTP {code})", retry_after=60)
    raise BraveError(f"réponse inattendue de Brave (HTTP {code})")


def _params(query, count, time_range, page, country, lang):
    q = " ".join(str(query).split())
    q = " ".join(q.split(" ")[:50])[:400]                  # limites de Brave (400 caractères, 50 mots)
    p = {"q": q, "count": max(1, min(int(count), 20)), "offset": max(0, min(int(page) - 1, 9)),   # offset = numéro de page, de 0 à 9
         "text_decorations": "false",                      # sans balises <strong> dans les extraits (le texte est nettoyé quand même plus loin)
         "safesearch": "strict"}                           # aucun contenu pour adultes (« moderate », par défaut, garde les sites pour adultes)
    country, lang = str(country or "").upper(), str(lang or "").lower()
    if country: p["country"] = country
    if lang:
        p["search_lang"] = lang
        if lang == "fr": p["ui_lang"] = "fr-" + (country if country in ("FR", "BE", "CA", "CH") else "FR")
    if time_range in FRESHNESS: p["freshness"] = FRESHNESS[time_range]
    return p


def search(key, query, count=8, time_range=None, page=1, country="FR", lang="fr", http=None, timeout=15, sleep=time.sleep, clock=time.monotonic):
    """Résultats [{"title", "url", "content", "engines": ["braveapi"]}] (liens http/https seulement), éventuellement vide. Lève BraveError.
    Une réponse 200 sans résultat n'est PAS une erreur : l'appelant décide de réessayer ou non."""
    global _last
    if not key: raise BraveError("clé Brave absente", fatal=True)
    if http is None:
        import requests as http
    params = _params(query, count, time_range, page, country, lang)
    headers = {"X-Subscription-Token": key, "Accept": "application/json"}
    for attempt in (1, 2):
        with _gate:
            wait = MIN_INTERVAL - (clock() - _last)
            if wait > 0: sleep(wait)
            try:
                r = http.get(SEARCH_URL, params=params, headers=headers, timeout=timeout)
            except Exception as e:                         # réseau : le texte de l'erreur peut citer l'adresse, jamais la clé (en-tête)
                _last = clock()
                raise BraveError(f"Brave injoignable ({type(e).__name__})")
            _last = clock()
        if getattr(r, "status_code", 0) == 429 and attempt == 1 and _body_code(r) not in ("QUOTA_LIMITED", "CREDIT_EXHAUSTED", "USAGE_LIMIT_EXCEEDED"):
            hdrs = getattr(r, "headers", None) or {}
            sleep(max(1.0, min(_first_number(hdrs.get("X-RateLimit-Reset"), 1.0), 3.0)))      # trop vite : on attend le délai de Brave puis on réessaie une fois
            continue
        _raise_for(r)
        break
    try: data = r.json()
    except ValueError: raise BraveError("réponse de Brave illisible")
    if not isinstance(data, dict): raise BraveError("réponse de Brave de forme inattendue")
    web = data.get("web")
    items = web.get("results") if isinstance(web, dict) else None
    if items is None: items = []                           # aucun résultat web : la clé « web » est absente
    if not isinstance(items, list): raise BraveError("réponse de Brave de forme inattendue")
    out = []
    for item in items:
        if not isinstance(item, dict): continue
        url = str(item.get("url") or "").strip()
        if not url.lower().startswith(("http://", "https://")): continue
        extras = item.get("extra_snippets")
        content = str(item.get("description") or "") or (str(extras[0]) if isinstance(extras, list) and extras else "")
        out.append({"title": str(item.get("title") or "")[:300], "url": url, "content": content, "engines": ["braveapi"]})
    return out
