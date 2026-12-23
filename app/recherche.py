"""Recherche web d'Athena : fournisseurs (Brave en direct, Tavily, SearXNG, mode « mixte »), compteurs et quotas,
nettoyage des résultats, limitation à certains sites, nom des moteurs sous les cartes Sources.

Ce que le moteur CHERCHE (mots-clés, période) et ce qu'il FAIT des résultats (résumé, cartes) restent dans engine.py.
Les réglages viennent de config.py (`config.BRAVE_BLOCK`...) et les clés de `config.get_secret`, lus au moment de l'appel.
"""
import html, re, threading, time
import requests
import config
import brave as brave_mod                       # Brave en direct (voir brave.py)
import routines as routines_mod                 # filtre des sites (voir routines.py)
import tavily as tavily_mod                     # Tavily (voir tavily.py)
import usage as usage_mod                       # compteur mensuel de Brave (voir usage.py)


_TAG_RE = re.compile(r"</?[A-Za-z][^<>]{0,200}>")       # une vraie balise (<strong>, </b>, <a href=…>), pas « 2 < 3 et 5 > 4 »


def clean_result_text(value):
    """Texte d'un résultat de recherche mis au propre : balises HTML retirées (<strong>…), entités décodées (&#x27; → ', &amp; → &, &quot; → "),
    espaces unifiés. Certains moteurs (Brave) renvoient leurs extraits en HTML : sans ça, « d&#x27;ingrates » arrivait au modèle (qui le recopiait),
    puis le retrait des « # » du texte affiché/dit le transformait en « d&x27;ingrates »."""
    text = str(value or "")
    if "<" in text: text = _TAG_RE.sub(" ", text)
    if "&" in text:
        text = html.unescape(text)
        if "&" in text: text = html.unescape(text)        # texte doublement échappé (&amp;#x27;)
    return " ".join(text.split())


def clean_results(results):
    """Nettoie `title` et `content` de chaque résultat (copie : la réponse d'origine n'est pas modifiée). Les autres champs restent tels quels."""
    out = []
    for res in results or []:
        if isinstance(res, dict):
            res = dict(res)
            for key in ("title", "content"):
                if key in res: res[key] = clean_result_text(res[key])
        out.append(res)
    return out



def searx_user():
    """Nom d'utilisateur de ton SearXNG : la variable d'environnement ATHENA_SEARX_USER si elle existe, sinon [recherche] utilisateur de config.toml."""
    return config.get_secret("ATHENA_SEARX_USER") or config.SEARX_USER


def searx_failed_engines(data):
    """Moteurs signalés en échec par SearXNG quand il ne renvoie AUCUN résultat : liste de (moteur, raison), vide sinon.
    La réponse JSON de SearXNG contient `unresponsive_engines` = [[moteur, raison], ...]. Sans résultat ET avec des moteurs en échec,
    « aucun résultat » ne veut pas dire « ça n'existe pas » mais « la recherche ne marche pas » (ex. 08/12/2026 : DNS du conteneur en panne)."""
    if not isinstance(data, dict) or data.get("results"): return []
    out = []
    for item in data.get("unresponsive_engines") or []:
        if isinstance(item, (list, tuple)) and item:
            out.append((str(item[0])[:40], str(item[1])[:60] if len(item) > 1 else ""))
        elif isinstance(item, str):
            out.append((item[:40], ""))
    return out[:10]


_usage = None                  # compteur mensuel des recherches Brave (créé à la première utilisation)
_TAVILY_NOTIFY = None          # appelé quand les crédits Tavily changent (voir AssistantEngine._emit_tavily)
_USAGE_NOTIFY = None           # appelé après chaque recherche comptée : l'interface met son compteur à jour (voir AssistantEngine._emit_usage)


def usage_store():
    global _usage
    if _usage is None: _usage = usage_mod.UsageStore()
    return _usage


_official = {"used": None, "month": None}      # dernière lecture chez Brave (API d'administration) : requêtes du mois, mois (AAAA-MM)
_official_lock = threading.Lock()


def set_official_usage(used, month):
    with _official_lock:
        _official["used"], _official["month"] = used, month


def usage_info():
    """{"used", "limit", "month", "source"} : recherches Brave de ce mois-ci, quota mensuel, mois (AAAA-MM).
    `source` = « brave » si le chiffre vient de Brave lui-même (tous les usages), « athena » si c'est le comptage local (Athena seule).
    On affiche le plus grand des deux : Brave a 5 à 10 minutes de retard, jamais moins que ce qu'Athena sait avoir fait."""
    local, month = usage_store().brave_count(), usage_mod.current_month()
    with _official_lock:
        off = _official["used"] if (_official["month"] == month and isinstance(_official["used"], int)) else None
    used, source = (off, "brave") if (off is not None and off >= local) else (local, "athena")
    # active : Brave sert vraiment (clé de recherche Brave, ou déjà des requêtes comptées ce mois-ci, par exemple via SearXNG) ;
    # sinon l'interface masque l'encart (une installation avec Tavily seul n'a rien à faire d'un « 0 / 1000 » Brave)
    active = bool(used) or bool(config.get_secret(config.BRAVE_KEY_ENV))
    return {"used": used, "limit": config.BRAVE_QUOTA, "month": month, "source": source, "warn": config.BRAVE_WARN, "block": config.BRAVE_BLOCK,
            "active": active}


def brave_level(used=None):
    """0 = normal, 1 = alerte (liseré orange, `BRAVE_WARN`), 2 = Brave bloqué (`BRAVE_BLOCK`). Sans compteur affiché on ne sait pas : jamais de blocage."""
    if not config.BRAVE_COUNTER: return 0
    if used is None: used = usage_info()["used"]
    if config.BRAVE_BLOCK > 0 and used >= config.BRAVE_BLOCK: return 2
    if config.BRAVE_WARN > 0 and used >= config.BRAVE_WARN: return 1
    return 0


def searx_extra_params():
    """Paramètres à ajouter à CHAQUE recherche envoyée à SearXNG : vides en temps normal ; quand le quota Brave est presque atteint
    (`BRAVE_BLOCK`), `engines` limite la recherche aux moteurs de `BRAVE_BLOCK_ENGINES` (sans Brave : aucune requête n'est consommée).
    `safesearch` = 2 (strict) : les moteurs écartent les contenus pour adultes (constaté le 23/12/2026 : un site
    pornographique dans les sources d'une question sur la théorie des cordes, venu de Bing par SearXNG)."""
    if brave_level() < 2: return dict(SEARX_SAFE)
    names = [str(n).strip() for n in config.BRAVE_BLOCK_ENGINES if str(n).strip() and str(n).strip() != config.BRAVE_QUOTA_ENGINE] or ["google cse"]
    return {**SEARX_SAFE, "engines": ",".join(names)}


SEARX_SAFE = {"safesearch": 2}           # filtre des contenus pour adultes de SearXNG : 0 = aucun, 1 = modéré, 2 = strict


# ------------------------------------------------------------------ Tavily : recherche web de secours
_tavily = {"off_until": 0.0, "used": None, "limit": None, "checked": 0.0, "error": ""}      # état partagé (crédits du cycle, pause après erreur)
_tavily_lock = threading.Lock()


def _tavily_fail(e):
    """Une erreur Tavily : on met Tavily en pause un moment (clé refusée 24 h, plafond atteint 1 h, limite de débit : le délai demandé, sinon 5 min) et on l'écrit une fois."""
    pause = 86400 if e.fatal else 3600 if e.quota else e.retry_after or 300
    with _tavily_lock:
        _tavily["off_until"] = time.time() + pause
        first = _tavily["error"] != str(e)
        _tavily["error"] = str(e)
    if first: print(f"[Recherche] {e} : Tavily en pause {pause // 60 if pause >= 120 else pause} {'min' if pause >= 120 else 's'}.")


def _tavily_cap(limit):
    """Nombre de crédits à partir duquel Tavily est mis en pause : le plus bas de `TAVILY_BLOCK` et de (plafond - réserve). None si rien n'est connu."""
    caps = ([config.TAVILY_BLOCK] if config.TAVILY_BLOCK > 0 else []) + ([max(0, limit - config.TAVILY_RESERVE)] if limit is not None else [])
    return min(caps) if caps else None


def tavily_info():
    """{"used", "limit", "warn", "block"} : crédits Tavily du cycle pour l'encart du haut, ou None tant qu'ils ne sont pas connus."""
    with _tavily_lock: used, limit = _tavily["used"], _tavily["limit"]
    if used is None or not limit: return None
    return {"used": used, "limit": limit, "warn": config.TAVILY_WARN, "block": max(1, _tavily_cap(limit))}


def _tavily_notify():
    if _TAVILY_NOTIFY:
        try: _TAVILY_NOTIFY()
        except Exception: pass


def tavily_refresh_usage():
    """Lit chez Tavily les crédits utilisés / le plafond du cycle (GET /usage, ne coûte aucun crédit)."""
    key = config.get_secret(config.TAVILY_KEY_ENV) if config.TAVILY_ACTIVE else None
    if not key: return False
    try:
        used, limit = tavily_mod.usage(key)
    except tavily_mod.TavilyError as e:
        _tavily_fail(e)
        return False
    with _tavily_lock:
        _tavily.update(used=used, limit=limit, checked=time.time(), error="")
    _tavily_notify()
    return True


def tavily_available():
    """Tavily est utilisable : activé, clé présente, pas en pause, et moins de crédits utilisés que `_tavily_cap`."""
    if not config.TAVILY_ACTIVE or not config.get_secret(config.TAVILY_KEY_ENV): return False
    now = time.time()
    with _tavily_lock:
        if _tavily["off_until"] > now: return False
        stale = now - _tavily["checked"] > 600
    if stale: tavily_refresh_usage()
    with _tavily_lock:
        if _tavily["off_until"] > time.time(): return False
        used, limit = _tavily["used"], _tavily["limit"]
    cap = _tavily_cap(limit)
    return not (used is not None and cap is not None and used >= cap)


_SITE_OP_RE = re.compile(r"\bsite:([^\s()]+)")
_SITE_GROUP_RE = re.compile(r"\(?\s*site:[^\s()]+(?:\s+OR\s+site:[^\s()]+)*\s*\)?")


def site_query(query, sites):
    """Ajoute à la requête « site:a » ou « (site:a OR site:b) » (Brave, Bing, Google les comprennent ; Tavily les reçoit en include_domains)."""
    if not sites: return query
    ops = " OR ".join(f"site:{d}" for d in sites)
    return f"{query} ({ops})" if len(sites) > 1 else f"{query} {ops}"


def is_section_page(url):
    """Vrai pour une page d'accueil ou de rubrique (« franceinfo.fr/ », « …/politique/ ») : son extrait ne dit rien
    de l'actualité. Une page d'article a d'habitude un nom long, des tirets, un numéro ou une extension (.html)."""
    from urllib.parse import urlparse
    try: path = urlparse(str(url)).path.strip("/")
    except ValueError: return False
    if not path: return True
    last = path.split("/")[-1]
    if any(c.isdigit() for c in path) or last.lower().endswith((".html", ".htm", ".php", ".shtml")): return False
    return len(last) < 25 and last.count("-") < 3


def balance_by_site(results, sites):
    """Les résultats, un site après l'autre (dans l'ordre des sites), les articles avant les pages d'accueil ou de rubrique.
    Constat du 19/12/2026 : avec « franceinfo.fr, lecanardenchaine.fr, politique-france.info », les 3 fournisseurs plaçaient
    franceinfo en tête et les sources affichées venaient toutes de lui. Retourne (résultats, {site: nombre trouvé})."""
    groups = {d: [] for d in sites}
    for x in results:
        site = next((d for d in sites if routines_mod.on_sites(x.get("url"), [d])), None)
        if site: groups[site].append(x)
    counts = {d: len(g) for d, g in groups.items()}
    queues = [sorted(g, key=lambda x: is_section_page(x.get("url"))) for g in groups.values()]   # tri stable : l'ordre des fournisseurs est gardé
    out = []
    while any(queues):
        for q in queues:
            if q: out.append(q.pop(0))
    return out, counts


# Un nom de site écrit dans une question (« résume l'actualité de lecanardenchaine.fr ») : la recherche se limite à ce site.
# Seulement les fins de nom courantes, ou n'importe laquelle si le mot « site » est dans la phrase (sinon « node.js » deviendrait un site).
_DOMAIN_IN_TEXT_RE = re.compile(r"(?<![\w@/.-])((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24})(?![\w-])", re.I)
_COMMON_TLDS = {"fr", "com", "org", "net", "info", "eu", "gov", "int", "edu", "be", "ch", "ca", "lu", "news", "io", "tv", "uk", "de", "it", "es"}


def sites_in_text(text):
    """Les sites cités dans un message (« politique-france.info », « www.nasa.gov ») ; liste vide sinon."""
    text = str(text or "")
    any_tld = re.search(r"\bsites?\b", text, re.I) is not None
    found = []
    for m in _DOMAIN_IN_TEXT_RE.finditer(text):
        d = m.group(1).lower().rstrip(".")
        if d.startswith("www."): d = d[4:]
        if (any_tld or d.rsplit(".", 1)[-1] in _COMMON_TLDS) and d not in found:
            good, bad = routines_mod.parse_sites(d)
            if good and not bad: found.append(good[0])
    return found[:routines_mod.MAX_SITES]


def _tavily_call(query, time_range=None, limit=8):
    """(résultats, erreur). erreur=True : Tavily n'est pas utilisable ou a échoué ; ([], False) : Tavily a répondu mais n'a rien trouvé."""
    if not tavily_available(): return [], True
    domains = _SITE_OP_RE.findall(query)                    # « (site:a OR site:b) » : Tavily a son option officielle include_domains
    if domains: query = " ".join(_SITE_GROUP_RE.sub(" ", query).split())
    try:
        found = tavily_mod.search(config.get_secret(config.TAVILY_KEY_ENV), query, max_results=min(max(limit, 1), 20), time_range=time_range,
                                  **({"domains": domains} if domains else {}))
    except tavily_mod.TavilyError as e:
        _tavily_fail(e)
        return [], True
    with _tavily_lock:
        if _tavily["used"] is not None: _tavily["used"] += 1                   # une recherche « basic » = 1 crédit (relu chez Tavily toutes les 10 min)
        used, cap = _tavily["used"], _tavily["limit"]
    _tavily_notify()
    print(f"[Recherche] Tavily : {len(found)} résultat(s)" + (f" (crédits du cycle : {used} / {cap})" if used is not None and cap else ""))
    return found, False


def tavily_search(query, time_range=None, limit=8):
    """Résultats Tavily [{title, url, content, engines}] ou None (indisponible, erreur ou rien trouvé : l'appelant continue sans Tavily)."""
    found, _ = _tavily_call(query, time_range, limit)
    return found or None


# ------------------------------------------------------------------ Recherche web : quel fournisseur ?
def searx_configured():
    return bool(config.SEARX_URL and config.get_secret("ATHENA_SEARX_PASSWORD"))


def search_mode(mixed=True):
    """Fournisseur principal de la recherche web : « mixte » (tous ceux qui sont configurés à la fois, voir mixed_search ; avec mixed=False, traité
    comme « auto » : offres d'emploi), « searxng » (ton serveur), « brave » (API Brave en direct, clé ATHENA_BRAVE_KEY) ou « tavily »
    (clé ATHENA_TAVILY_KEY seule). Chaîne vide : rien n'est configuré. Réglage [recherche] fournisseur : « auto » (SearXNG s'il est configuré, sinon
    Brave, sinon Tavily) ou un nom précis (sans repli sur un autre fournisseur s'il n'est pas configuré). Tavily reste toujours le secours des deux autres."""
    avail = {"searxng": searx_configured(), "brave": bool(config.get_secret(config.BRAVE_KEY_ENV)), "tavily": bool(config.TAVILY_ACTIVE and config.get_secret(config.TAVILY_KEY_ENV))}
    wanted = str(config.SEARCH_PROVIDER or "auto").strip().lower()
    if wanted == "mixte" and mixed: return "mixte" if any(avail.values()) else ""
    if wanted in avail: return wanted if avail[wanted] else ""
    for name in ("searxng", "brave", "tavily"):
        if avail[name]: return name
    return ""


def search_not_configured_text():
    return ("la recherche web n'est pas configurée (clé Brave : variable ATHENA_BRAVE_KEY ; ou ton SearXNG : adresse [recherche] url de config.toml "
            "et variable ATHENA_SEARX_PASSWORD ; ou clé Tavily : variable ATHENA_TAVILY_KEY)")


_brave = {"off_until": 0.0, "error": ""}            # état de Brave en direct : pause après une erreur (clé refusée 24 h, quota 1 h, limite de débit : le délai demandé)
_brave_lock = threading.Lock()


def _brave_fail(e):
    pause = 86400 if e.fatal else 3600 if e.quota else e.retry_after or 0
    with _brave_lock:
        _brave["off_until"] = time.time() + pause if pause else 0.0
        first = _brave["error"] != str(e)
        _brave["error"] = str(e)
    if first: print(f"[Recherche] {e}" + (f" : Brave en pause {pause // 60 if pause >= 120 else pause} {'min' if pause >= 120 else 's'}." if pause else "."))


def _count_brave():
    """Compte une recherche Brave de plus (un nombre par mois, jamais d'adresse ni de requête) et prévient l'interface."""
    if not config.BRAVE_COUNTER: return
    usage_store().add_brave()
    if _USAGE_NOTIFY:
        try: _USAGE_NOTIFY()
        except Exception: pass


def _brave_call(query, time_range=None, limit=8, page=1):
    """(résultats, raison). raison="" : Brave a répondu (même sans résultat) ; sinon pourquoi il n'a pas répondu (bloqué, en pause, en erreur)."""
    if brave_level() >= 2: return [], "quota presque atteint"
    with _brave_lock:
        if _brave["off_until"] > time.time(): return [], _brave["error"] or "en pause"
    try:
        found = brave_mod.search(config.get_secret(config.BRAVE_KEY_ENV), query, count=min(max(limit, 1), 20), time_range=time_range, page=page,
                                 country=config.BRAVE_COUNTRY, lang=config.BRAVE_LANG)
    except brave_mod.BraveError as e:
        _brave_fail(e)
        return [], str(e)
    _count_brave()
    print(f"[Recherche] Brave : {len(found)} résultat(s)")
    return found, ""


def direct_search(query, time_range=None, limit=8, page=1):
    """Recherche web SANS SearXNG (modes « brave » et « tavily ») : Brave en direct, Tavily en secours (Brave en pause, en erreur ou bloqué à `BRAVE_BLOCK`).
    Retourne (résultats, pannes). `pannes` = [(nom, raison)] des fournisseurs qui n'ont pas répondu, seulement s'il n'y a aucun résultat ;
    ([], []) veut dire « le moteur a répondu : rien trouvé », ce qui n'est pas une panne. `page` > 1 : seulement Brave (Tavily n'a pas de pages)."""
    mode = search_mode()
    failed = []
    if page > 1 and mode != "brave": return [], []
    if mode == "brave":
        found, why = _brave_call(query, time_range, limit, page)
        if not why: return found, []                               # même sans résultat : Brave a répondu, ce n'est pas une panne
        failed.append(("brave", why[:60]))
        if page > 1: return [], failed
    if not (config.TAVILY_ACTIVE and config.get_secret(config.TAVILY_KEY_ENV)): return [], failed or [("tavily", "clé absente")]
    found, err = _tavily_call(query, time_range, limit)
    if found: return found, []
    if err: failed.append(("tavily", "indisponible ou en erreur"))
    elif not failed: return [], []                                 # Tavily a répondu : rien trouvé
    return [], failed


def direct_data(query, time_range=None, limit=8, page=1):
    """Comme direct_search, mais sous la forme d'une réponse SearXNG ({"results", "unresponsive_engines"}) : le reste du code n'a rien à changer."""
    found, failed = direct_search(query, time_range, limit, page)
    data = {"results": found}
    if not found and failed: data["unresponsive_engines"] = [[n, r] for n, r in failed]
    return data


# ------------------------------------------------------------------ Recherche « mixte » : Brave, Tavily et SearXNG en même temps
def _searx_mix_call(query, time_range=None, limit=8):
    """(résultats, raison) de ton SearXNG pour la recherche mixte : seulement `MIX_SEARX_ENGINES`, jamais Brave (déjà interrogé en direct : sinon
    chaque question coûterait deux requêtes de son quota)."""
    names = [str(n).strip() for n in config.MIX_SEARX_ENGINES]
    names = [n for n in names if n and n != config.BRAVE_QUOTA_ENGINE] or ["google cse", "bing"]
    try:
        r = requests.get(config.SEARX_URL, params={"q": query, "format": "json", "engines": ",".join(names), **SEARX_SAFE, **({"time_range": time_range} if time_range else {})},
                         timeout=10, auth=(searx_user(), config.get_secret("ATHENA_SEARX_PASSWORD")))
        r.raise_for_status()
        data = r.json()
    except (requests.exceptions.RequestException, ValueError) as e:
        return [], f"SearXNG injoignable ({type(e).__name__})"      # jamais l'adresse
    note_searx_response(data)                                       # 0 requête Brave attendue ; comptée quand même si ton serveur en a fait une
    found = [dict(x, provider="searxng") for x in (data.get("results") or []) if isinstance(x, dict)][:limit]
    if not found:
        failed = searx_failed_engines(data)
        if failed: return [], searx_failed_text(failed, True)
    print(f"[Recherche] SearXNG : {len(found)} résultat(s)")
    return found, ""


def _url_key(url):
    """Adresse simplifiée pour reconnaître la même page trouvée par deux fournisseurs (http/https, www., « / » final et ancre ignorés)."""
    return re.sub(r"^https?://(www\.)?", "", str(url).strip(), flags=re.I).split("#")[0].rstrip("/").lower()


# --- Résultats hors sujet (constat du 23/12/2026) : « Frank Drake est-il encore en activité ? » → carte « FRANK ORIGINAL - Pièces
# d'usure pour la technique agricole » (Bing via SearXNG : le mot « Frank » seul suffisait). Un résultat doit parler du sujet.
_GENERIC_WORDS = set("""le la les l un une des de du d au aux en dans sur pour par avec sans et ou a est sont il elle ils elles qui que quoi quel quelle
quels quelles comment pourquoi quand combien ce cet cette ces son sa ses leur leurs mon ma mes ton ta tes se s y ne pas plus moins tres
encore toujours actuellement aujourd hui maintenant derniers dernieres dernier derniere nouveaux nouvelles nouveau nouvelle recents recentes
recent recente actualite actualites actu infos info recherche recherches avancees avancee travaux etudes etude decouvertes activite
vivant vivante vie mort morte decede decedee devenu devient situation statut prix combien cout coute site
resultat resultats score scores classement match matchs meteo temperature news explique parle""".split())


def _subject_words(query):
    """(noms propres, autres mots du sujet) d'une requête, normalisés. Nom propre = mot à majuscule qui n'est pas un mot courant."""
    q = re.sub(r"\bsite:\S+|\(|\)|\bOR\b", " ", str(query))
    proper, other = [], []
    for w in re.findall(r"[^\W\d_][\w'’-]*", q):
        for part in re.split(r"['’-]", w):
            n = config.normalize_text(part).strip()
            if len(n) < 2 or n in _GENERIC_WORDS: continue
            (proper if part[:1].isupper() else other).append(n)
    return list(dict.fromkeys(proper)), [w for w in dict.fromkeys(other) if len(w) >= 4]


def _has_word(text, word):
    """Mot présent dans le texte normalisé (début de mot : « corde » trouve « cordes »)."""
    stem = word[:max(4, len(word) - 2)] if len(word) > 5 else word
    return re.search(r"\b" + re.escape(stem), text) is not None


def relevant_results(results, query):
    """Écarte les résultats qui ne parlent pas du sujet de la requête : tous ses noms propres doivent y figurer (titre, extrait ou adresse),
    sinon au moins 1 de ses autres mots (2 s'il y en a 3 ou plus). Rien n'est écarté si tout le serait (mieux vaut un résultat douteux
    que plus rien). Retourne (résultats gardés, nombre écartés)."""
    proper, other = _subject_words(query)
    if not proper and not other: return list(results), 0
    need = 0 if proper else (2 if len(other) >= 3 else 1)
    kept = []
    for r in results:
        if not isinstance(r, dict): continue
        text = " ".join(config.normalize_text(" ".join(str(r.get(k) or "") for k in ("title", "content", "url"))).split())
        if proper and not all(_has_word(text, w) for w in proper): continue
        if need and sum(_has_word(text, w) for w in other) < need: continue
        kept.append(r)
    if not kept: return list(results), 0
    return kept, len(results) - len(kept)


def interleave_results(lists):
    """Un résultat de chaque liste à tour de rôle, sans doublon : si une page a déjà été prise, la liste donne sa suivante. Liens http(s) seulement."""
    queues, seen, out = [list(x) for x in lists], set(), []
    while any(queues):
        for q in queues:
            while q:
                res = q.pop(0)
                url = str(res.get("url") or "").strip() if isinstance(res, dict) else ""
                if not url.lower().startswith(("http://", "https://")) or _url_key(url) in seen: continue
                seen.add(_url_key(url))
                out.append(res)
                break
    return out


def mixed_data(query, periods=(None,), limit=8):
    """Recherche mixte, sous la forme d'une réponse SearXNG : Tavily, Brave et SearXNG interrogés en même temps, résultats alternés dans cet ordre
    (les 3 premiers viennent donc des 3 fournisseurs ; Tavily d'abord : c'est le fournisseur principal). `periods` : périodes essayées dans l'ordre par chaque fournisseur tant qu'il ne trouve rien.
    Un fournisseur non configuré est ignoré ; en panne, en pause ou trop lent (`MIX_TIMEOUT`), les autres complètent."""
    def tavily_call(q, tr, n):
        found, err = _tavily_call(q, tr, n)
        return found, "indisponible ou en erreur" if err else ""
    calls = []
    if config.TAVILY_ACTIVE and config.get_secret(config.TAVILY_KEY_ENV): calls.append(("Tavily", tavily_call))
    if config.get_secret(config.BRAVE_KEY_ENV): calls.append(("Brave", _brave_call))
    if searx_configured(): calls.append(("SearXNG", _searx_mix_call))
    answers = {}
    deadline = time.monotonic() + config.MIX_TIMEOUT
    def work(name, call):
        found, why = [], ""
        try:
            for tr in periods:
                if time.monotonic() >= deadline: break             # trop tard : inutile de consommer une requête de plus
                found, why = call(query, tr, limit)
                if found or why: break
        except Exception as e:
            found, why = [], f"erreur ({type(e).__name__})"
        answers[name] = (found, why)
    threads = [threading.Thread(target=work, args=c, daemon=True) for c in calls]
    for t in threads: t.start()
    for t in threads: t.join(max(0.0, deadline - time.monotonic()))
    done = [(name, *answers.get(name, ([], "trop lent"))) for name, _ in calls]
    print("[Recherche] mixte : " + ", ".join(f"{name} {why or len(found)}" for name, found, why in done))
    results = interleave_results([found for _, found, _ in done])
    data = {"results": results}
    if not results:
        failed = [[name, why[:60]] for name, _, why in done if why]
        if failed: data["unresponsive_engines"] = failed
    return data


def _quota_engine_queried(data, name):
    """Vrai si la réponse de SearXNG montre que le moteur du quota (ex. « braveapi ») a été interrogé : il a donné des résultats, ou il a échoué
    sans être « suspendu » (un moteur suspendu n'a pas été appelé, donc n'a rien consommé)."""
    if not isinstance(data, dict) or not name: return False
    for res in data.get("results") or []:
        if isinstance(res, dict) and name in (res.get("engines") or [res.get("engine")]): return True
    for item in data.get("unresponsive_engines") or []:
        if isinstance(item, (list, tuple)) and item and item[0] == name and "suspend" not in str(item[1] if len(item) > 1 else "").lower(): return True
    return False


def note_searx_response(data):
    """Compte une recherche Brave de plus si cette réponse de SearXNG en a consommé une. Aucune adresse, requête ni résultat n'est enregistré :
    seulement un nombre par mois."""
    if not _quota_engine_queried(data, config.BRAVE_QUOTA_ENGINE): return
    _count_brave()


def searx_failed_text(failed, with_reason=False):
    """« brave, duckduckgo, google cse » (avec with_reason : « brave (trop de requêtes), duckduckgo (CAPTCHA) »)."""
    return ", ".join(f"{n} ({r})" if (with_reason and r) else n for n, r in failed)


ENGINE_LABELS = {"google cse": "Google", "google": "Google", "braveapi": "Brave", "brave": "Brave", "tavily": "Tavily", "duckduckgo": "DuckDuckGo", "duckduckgo web": "DuckDuckGo",
                 "bing": "Bing", "wikipedia": "Wikipédia", "wikidata": "Wikidata", "qwant": "Qwant", "yahoo": "Yahoo", "yandex": "Yandex",
                 "mojeek": "Mojeek", "startpage": "Startpage"}          # noms de moteurs de SearXNG -> noms lisibles


def engines_label(names):
    """« Google + Brave » : les moteurs de recherche qui ont trouvé un résultat (SearXNG les donne dans `engines`, un résultat trouvé par
    deux moteurs est fusionné). Chaîne vide s'il n'y a rien d'exploitable."""
    out = []
    for n in names or []:
        if not isinstance(n, str) or not n.strip(): continue
        label = ENGINE_LABELS.get(n.strip().lower(), n.strip()[:30].capitalize())
        if label not in out: out.append(label)
    return " + ".join(out[:4])


def via_of(res):
    """Moteur(s) d'un résultat SearXNG (champ `engines`, sinon `engine`), prêt à afficher."""
    label = engines_label((res.get("engines") if isinstance(res, dict) else None) or [res.get("engine") if isinstance(res, dict) else None])
    if isinstance(res, dict) and res.get("provider") == "searxng":  # recherche mixte : on dit aussi que le lien vient de ton serveur
        return f"SearXNG ({label})" if label else "SearXNG"
    return label
