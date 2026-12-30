"""Mails d'Athena (lecture seule : ni envoi, ni suppression, ni marquage « lu ») : lecture des non lus par IMAP, nombre dit à voix haute,
capsules à l'écran, et bouton « Ouvrir ma messagerie » (Thunderbird, Outlook, eM Client, Mailbird ou webmail).

Le résumé par le modèle reste dans engine.py (AssistantEngine._mail_summary). Les réglages viennent de config.py
(`config.MAIL_ACCOUNTS`, `config.MAIL_APP`...) et les mots de passe de `config.get_secret`, lus au moment de l'appel.
"""
import datetime, email, imaplib, os, re, shutil, ssl, subprocess
from email import policy
from email.utils import parseaddr, parsedate_to_datetime
from html.parser import HTMLParser
import config
import plateforme

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)          # masque la console des sous-programmes sous Windows
_LINK_RE = re.compile(r"https?://[^\s<>\"']+", re.I)             # liens retirés du texte des mails


# =====================================================================================
#  Outil « mails » (lecture seule : ni envoi, ni suppression, ni marquage « lu »)
# =====================================================================================
class MailError(Exception):
    """Boîte mail illisible : le message est affiché tel quel à l'utilisateur (jamais de mot de passe dedans)."""


# --- Bouton « Ouvrir ma messagerie » (affiché sous un résumé de mails non lus ; jamais prononcé) ---
# Réglage [mails] messagerie : "auto" (le premier logiciel connu trouvé, sinon les adresses web des boîtes), un logiciel connu, "web", "aucun",
# ou le chemin d'un .exe. Les emplacements habituels d'eM Client et de Mailbird sont supposés : Windows les donne normalement (« App Paths »).
MAIL_APPS = {
    "thunderbird": {"nom": "Thunderbird", "exe": "thunderbird.exe", "args": ["-mail"],
                    "dossiers": [("ProgramFiles", "Mozilla Thunderbird"), ("ProgramFiles(x86)", "Mozilla Thunderbird"),
                                 ("LOCALAPPDATA", r"Programs\Thunderbird"), ("LOCALAPPDATA", "Mozilla Thunderbird")]},
    "outlook":     {"nom": "Outlook", "exe": "outlook.exe", "args": [],
                    "dossiers": [(v, sub) for v in ("ProgramFiles", "ProgramFiles(x86)")
                                 for sub in (r"Microsoft Office\root\Office16", r"Microsoft Office\Office16", r"Microsoft Office\root\Office15")]},
    "emclient":    {"nom": "eM Client", "exe": "MailClient.exe", "args": [],
                    "dossiers": [("ProgramFiles(x86)", "eM Client"), ("ProgramFiles", "eM Client")]},
    "mailbird":    {"nom": "Mailbird", "exe": "Mailbird.exe", "args": [],
                    "dossiers": [("ProgramFiles(x86)", "Mailbird"), ("ProgramFiles", "Mailbird"), ("LOCALAPPDATA", r"Programs\Mailbird")]},
}
# Linux : programmes cherchés dans le PATH, puis aux emplacements habituels (paquet .deb ou snap d'Ubuntu).
if plateforme.LINUX:
    MAIL_APPS = {
        "thunderbird": {"nom": "Thunderbird", "exe": "thunderbird", "args": ["-mail"], "chemins": ["/usr/bin/thunderbird", "/snap/bin/thunderbird"]},
        "evolution":   {"nom": "Evolution", "exe": "evolution", "args": ["-c", "mail"], "chemins": ["/usr/bin/evolution"]},
        "geary":       {"nom": "Geary", "exe": "geary", "args": [], "chemins": ["/usr/bin/geary"]},
    }
# Adresse web devinée d'après le serveur IMAP d'une boîte (sinon : réglage « webmail » de la boîte).
WEBMAIL_GUESS = {"imap.gmail.com": "https://mail.google.com/", "imap.googlemail.com": "https://mail.google.com/",
                 "imap-mail.outlook.com": "https://outlook.live.com/mail/", "outlook.office365.com": "https://outlook.office.com/mail/",
                 "imap.mail.yahoo.com": "https://mail.yahoo.com/", "imap.mail.me.com": "https://www.icloud.com/mail/"}
MAIL_ICON_DIR = os.path.dirname(os.path.abspath(__file__))     # icônes extraites des logiciels (mail_icon_*.png, ignorées par Git)


def _app_path_from_registry(exe_name):
    """Chemin qu'un programme a déclaré à Windows (« App Paths »), ou None."""
    try: import winreg
    except ImportError: return None
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}") as k:
                value = winreg.QueryValue(k, None)
        except OSError:
            continue
        value = os.path.expandvars(str(value or "").strip().strip('"'))
        if value and os.path.isfile(value): return value
    return None


def find_mail_app(key):
    """Chemin du logiciel connu `key` (voir MAIL_APPS), ou None s'il n'est pas installé."""
    app = MAIL_APPS.get(key)
    if not app: return None
    candidates = [config.THUNDERBIRD_EXE] if key == "thunderbird" and config.THUNDERBIRD_EXE else []
    if not plateforme.WINDOWS:
        candidates += [shutil.which(app["exe"]), *app.get("chemins", [])]
        return next((c for c in candidates if c and os.path.isfile(c) and os.access(c, os.X_OK)), None)
    candidates.append(_app_path_from_registry(app["exe"]))
    candidates += [os.path.join(os.environ[v], sub, app["exe"]) for v, sub in app["dossiers"] if os.environ.get(v)]
    return next((c for c in candidates if c and os.path.isfile(c)), None)


def find_thunderbird():
    return find_mail_app("thunderbird")


def installed_mail_apps():
    """Logiciels de messagerie connus présents sur ce PC : [(clé, nom, chemin)]."""
    return [(k, a["nom"], p) for k, a in MAIL_APPS.items() if (p := find_mail_app(k))]


def webmail_of(acc):
    """Adresse web de la boîte : son réglage « webmail », sinon devinée d'après le serveur. Seulement http(s) ; None si inconnue."""
    url = str(acc.get("webmail") or "").strip()
    if not url:
        host = str(acc.get("serveur") or "").strip().lower()
        if host in ("127.0.0.1", "localhost", "::1") and acc.get("port") == 1143: url = "https://mail.proton.me/"    # Proton Mail Bridge
        else: url = WEBMAIL_GUESS.get(host, "")
    return url if re.match(r"https?://[^\s/]+", url, re.I) and len(url) <= 300 else None


def _app_target(exe, name=None, args=()):
    known = next((a for a in MAIL_APPS.values() if a["exe"].lower() == os.path.basename(exe).lower()), None)
    return {"kind": "app", "name": name or (known["nom"] if known else os.path.splitext(os.path.basename(exe))[0]),
            "exe": exe, "args": list(args or (known["args"] if known else []))}


def mail_targets():
    """Ce que le bouton ouvre, d'après [mails] messagerie : une liste de {"kind": "app", "name", "exe", "args"} ou {"kind": "web", "name", "url"}
    (un par boîte qui a une adresse web). Liste vide = pas de bouton."""
    choice = str(config.MAIL_APP or "auto").strip().strip('"')
    key = choice.lower()
    webs, seen = [], set()
    for _, acc in sorted(config.MAIL_ACCOUNTS.items(), key=lambda kv: (len(kv[0]), kv[0])):
        url = webmail_of(acc)
        if url and url not in seen:
            seen.add(url); webs.append({"kind": "web", "name": acc["nom"], "url": url})
    if key in ("aucun", "non", "none", ""): return []
    if key == "web": return webs
    if key in MAIL_APPS:
        exe = find_mail_app(key)
        return [_app_target(exe, MAIL_APPS[key]["nom"], MAIL_APPS[key]["args"])] if exe else []
    if key == "auto":
        found = installed_mail_apps()
        return [_app_target(found[0][2], found[0][1], MAIL_APPS[found[0][0]]["args"])] if found else webs
    path = os.path.expandvars(os.path.expanduser(choice))
    if not plateforme.WINDOWS:                  # Linux : un programme exécutable, donné par son chemin ou son nom (« evolution »)
        path = path if os.sep in path else (shutil.which(path) or "")
        return [_app_target(path)] if path and os.path.isfile(path) and os.access(path, os.X_OK) else []
    return [_app_target(path)] if path.lower().endswith(".exe") and os.path.isfile(path) else []


def open_mail_target(target):
    """Ouvre un logiciel de messagerie ou une adresse web (dans le navigateur par défaut). Lève MailError en cas d'échec."""
    if target.get("kind") == "web":
        url = target.get("url") or ""
        if not re.match(r"https?://", url, re.I): raise MailError("adresse web invalide")
        try: plateforme.open_target(url)
        except OSError as e: raise MailError(f"le navigateur n'a pas pu s'ouvrir ({e})")
        return url
    exe = target.get("exe") or ""
    if not os.path.isfile(exe): raise MailError(f"{target.get('name') or 'la messagerie'} est introuvable : vérifie « messagerie » dans config.toml")
    try:
        extra = {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)} if plateforme.WINDOWS else {"start_new_session": True}
        subprocess.Popen([exe, *target.get("args", [])], close_fds=True, **extra)
    except OSError as e:
        raise MailError(f"{target.get('name')} n'a pas pu s'ouvrir ({e})")
    return exe


def mail_icon_path(exe):
    """Où est rangée l'icône de ce logiciel (une par chemin d'exe)."""
    import hashlib
    return os.path.join(MAIL_ICON_DIR, f"mail_icon_{hashlib.sha1(os.path.normcase(exe).encode('utf-8')).hexdigest()[:10]}.png")


def prepare_mail_icons():
    """Extrait l'icône du logiciel de messagerie choisi (celle de son .exe) en PNG, une fois, pour le bouton. Retourne les chemins créés.
    Sans effet sur ton système : l'icône reste dans le dossier d'Athena, utilisée seulement pour l'affichage."""
    done = []
    if not plateforme.WINDOWS: return done          # Linux : le bouton garde son icône d'enveloppe (pas d'icône à extraire d'un .exe)
    for target in mail_targets():
        exe = target.get("exe")
        if target.get("kind") != "app" or not exe: continue
        icon = mail_icon_path(exe)
        try:
            if not (os.path.isfile(icon) and os.path.getmtime(icon) >= os.path.getmtime(exe)):
                q = lambda p: p.replace("'", "''")                          # apostrophe dans un chemin : doublée pour PowerShell
                script = ("Add-Type -AssemblyName System.Drawing; "
                          f"[System.Drawing.Icon]::ExtractAssociatedIcon('{q(exe)}').ToBitmap().Save('{q(icon)}', [System.Drawing.Imaging.ImageFormat]::Png)")
                subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", script],
                               capture_output=True, timeout=30, creationflags=_NO_WINDOW, check=True)
            if os.path.isfile(icon): done.append(icon)
        except (OSError, subprocess.SubprocessError):
            pass
    return done


_IMAP_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")   # IMAP veut des mois en anglais
_MAIL_NOUN_RE = re.compile(r"\b(mails?|emails?|courriels?|messagerie|courrier|boite de reception|boites? mails?)\b")
_MAIL_CUE_RE = re.compile(r"\b(resume|resumer|resumes|nouveau|nouveaux|recu|recus|recue|recues|lis|lire|regarde|verifie|verifier|"
                          r"consulte|consulter|importants?|urgents?|non lus?|y a t il|ai je|j ai|qu est ce que|quoi de neuf)\b")


def is_mail_request(text):
    """Vrai pour « résume mes mails », « j'ai des nouveaux mails ? »... (un message long n'en est pas une : c'est du texte collé)."""
    t = " ".join(config.normalize_text(text).split())
    return len(t.split()) <= 25 and bool(_MAIL_NOUN_RE.search(t) and _MAIL_CUE_RE.search(t))


class _HtmlText(HTMLParser):
    """Extrait le texte d'un mail HTML (sans scripts ni styles)."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self._skip = [], 0
    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head", "title"): self._skip += 1
        elif tag in ("br", "p", "div", "tr", "li", "h1", "h2", "h3"): self.parts.append(" ")
    def handle_endtag(self, tag):
        if tag in ("script", "style", "head", "title") and self._skip: self._skip -= 1
    def handle_data(self, data):
        if not self._skip: self.parts.append(data)


def _mail_text(msg):
    """Début du texte d'un mail : texte brut de préférence, sinon HTML nettoyé ; sans liens ni citations."""
    try:
        part = msg.get_body(preferencelist=("plain", "html"))
        if part is None: return ""
        content = part.get_content()
        if part.get_content_type() == "text/html":
            p = _HtmlText(); p.feed(content); content = " ".join(p.parts)
    except Exception:
        return ""
    lines = [l for l in content.splitlines() if not l.lstrip().startswith(">")]     # on saute les messages cités
    text = _LINK_RE.sub("", " ".join(lines))
    text = " ".join(text.split())
    return text[:config.MAIL_SNIPPET_CHARS]


class MailList(list):
    """Liste de mails lus d'une boîte, avec en plus `total` : le nombre de non lus de la période (peut dépasser ceux lus, cf. max_par_boite)."""
    def __init__(self, items=(), total=None):
        super().__init__(items)
        self.total = len(self) if total is None else total


def spoken_mail_count(total, shown, had_errors=False, summary=True):
    """Phrase dite à voix haute avant le résumé : « Tu as 5 nouveaux mails. J'écris le résumé à l'écran. »
    summary=False (routine du matin) : seulement le nombre, sans parler d'un résumé."""
    if total == 0:
        return "Je n'ai pas pu lire toutes tes boîtes, regarde l'écran." if had_errors else "Tu n'as aucun nouveau mail."
    text = f"Tu as {total} nouveau{'x' if total > 1 else ''} mail{'s' if total > 1 else ''}."
    if summary:
        text += " " + (f"J'écris à l'écran le résumé des {shown} plus récents." if shown < total else "J'écris le résumé à l'écran.")
    if had_errors: text += " Une boîte n'a pas pu être lue."
    return text


def mail_data(boxes, errors=(), listing=True):
    """Mails sous forme de données pour l'interface (une capsule par boîte), fabriquées par le code (sans modèle) :
    {"boxes": [{"name", "total", "mails": [{"when", "subject", "name", "addr"}]}], "errors": [phrases], "listing": bool}.
    listing=False (routine du matin) : seulement le nombre par boîte, sans la liste des mails. Les boîtes sans non lu sont omises."""
    out = []
    for box_name, mails in boxes:
        total = getattr(mails, "total", len(mails))
        if not total: continue
        rows = []
        if listing:
            for m in mails:
                name, addr = m.get("name"), m.get("addr")
                if name is None and addr is None: name, addr = parseaddr(str(m.get("from", "")))
                rows.append({"when": str(m.get("date") or ""), "subject": str(m.get("subject") or "") or "(sans objet)",
                             "name": str(name or ""), "addr": str(addr or "")})
        out.append({"name": box_name, "total": total, "mails": rows})
    return {"boxes": out, "errors": [f"⚠ Boîte illisible — {e}" for e in errors], "listing": bool(listing)}


def _connect(acc, password):
    """Connexion IMAP ouverte et identifiée (lève MailError ; jamais le mot de passe dans le message)."""
    host, port = acc["serveur"], acc["port"]
    ctx = ssl.create_default_context()
    if host in ("127.0.0.1", "localhost", "::1"):            # Proton Bridge : certificat auto-signé, uniquement sur ce PC
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    M = None
    try:
        if acc["securite"] == "ssl":
            M = imaplib.IMAP4_SSL(host, port, ssl_context=ctx, timeout=config.MAIL_TIMEOUT)
        else:
            M = imaplib.IMAP4(host, port, timeout=config.MAIL_TIMEOUT)
            M.starttls(ssl_context=ctx)
        M.login(acc["utilisateur"], password)
        return M
    except imaplib.IMAP4.error:
        if M is not None:
            try: M.logout()
            except Exception: pass
        raise MailError("connexion refusée : vérifie l'identifiant et le mot de passe (Gmail : il faut un mot de passe d'application)")


def test_account(acc, password):
    """Essai d'une boîte (réglages) : connexion, ouverture de la boîte de réception en LECTURE SEULE, puis déconnexion.
    Retourne le nombre de mails de la boîte de réception ; lève MailError. Rien n'est lu ni modifié."""
    if not password: raise MailError("mot de passe vide")
    M = None
    try:
        M = _connect(acc, password)
        typ, data = M.select("INBOX", readonly=True)
        if typ != "OK": raise MailError("connexion acceptée, mais la boîte de réception ne s'ouvre pas")
        try: return int(data[0])
        except (TypeError, ValueError, IndexError): return 0
    except (OSError, imaplib.IMAP4.error, ssl.SSLError):
        raise MailError("serveur injoignable ou réponse invalide : vérifie le serveur, le port et la sécurité")
    finally:
        if M is not None:
            try: M.logout()
            except Exception: pass


def fetch_unread_mails(acc):
    """Mails NON LUS récents d'une boîte, du plus récent au plus ancien. Connexion en lecture seule (EXAMINE + BODY.PEEK) :
    rien n'est marqué « lu », rien n'est modifié. Lève MailError avec un message en français."""
    password = config.get_secret(acc["mot_de_passe_env"])
    if not password:
        raise MailError("mot de passe absent : saisis-le dans les réglages (⚙ > Clés et services > Boîtes mail)")
    M = None
    try:
        M = _connect(acc, password)
        M.select("INBOX", readonly=True)
        d = datetime.date.today() - datetime.timedelta(days=-(-config.MAIL_HOURS // 24))
        typ, data = M.search(None, "UNSEEN", "SINCE", f"{d.day:02d}-{_IMAP_MONTHS[d.month - 1]}-{d.year}")
        all_ids = data[0].split() if typ == "OK" and data and data[0] else []
        ids = all_ids[-config.MAIL_MAX:]
        mails = MailList(total=len(all_ids))       # total = tous les non lus de la période ; on n'en lit que les plus récents
        for i in reversed(ids):
            typ, parts = M.fetch(i, "(BODY.PEEK[]<0.65536>)")        # 64 Ko max par mail, sans le marquer lu
            raw = next((p[1] for p in parts if isinstance(p, tuple)), None) if typ == "OK" else None
            if not raw: continue
            msg = email.message_from_bytes(raw, policy=policy.default)
            name, addr = parseaddr(str(msg.get("From", "")))
            try: when = parsedate_to_datetime(str(msg.get("Date"))).astimezone().strftime("%d/%m %H:%M")
            except Exception: when = ""
            mails.append({"from": f"{name} <{addr}>" if name else addr, "name": " ".join(str(name).split())[:80], "addr": addr[:120], "subject": " ".join(str(msg.get("Subject", "")).split())[:150],
                          "date": when, "text": _mail_text(msg)})
        return mails
    except (OSError, imaplib.IMAP4.error, ssl.SSLError):
        raise MailError("serveur injoignable ou réponse invalide")
    finally:
        if M is not None:
            try: M.logout()
            except Exception: pass
