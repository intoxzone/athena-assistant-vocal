"""Onglet « À propos » des réglages et pastille « Mise à jour » de l'en-tête (interface Qt d'Athena).

Mixin de la fenêtre principale (ui_qt.AthenaWindow), comme ui_services.py : il utilise ses outils (file de messages,
boutons sv_btn / sv_card…). La vérification elle-même (GitHub, une requête en lecture) est dans maj.py ; elle tourne dans
un fil à part et la réponse revient par la file de messages (type « call »).

Installation : Athena installée par l'installateur .exe → « Installer la mise à jour » (deux clics) télécharge
l'installateur, vérifie son empreinte (maj.download_setup), se ferme et laisse l'installateur faire puis la rouvrir.
Installée par Installer.bat (ZIP) → lien vers le nouvel installateur. Dossier Git → page de la version seulement.
"""
import datetime
import threading
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QWidget

import engine
import maj
from qtkit import *
from ui_services import open_help, open_url

CONFIRM_MS = 6000                # 2e clic attendu pendant 6 s
STARTUP_DELAY_MS = 8000          # vérification automatique : quelques secondes après l'ouverture (le modèle charge d'abord)
LICENSE_PAGE = f"{maj.REPO_PAGE}/blob/main/LICENSE"


def when_text(ts, now=None):
    """Horodatage → « aujourd'hui à 14 h 05 », « hier à 9 h 00 », « le 21/12 à 18 h 30 »."""
    try:
        d = datetime.datetime.fromtimestamp(ts)
    except (OverflowError, OSError, ValueError, TypeError):
        return ""
    today = datetime.datetime.fromtimestamp(time.time() if now is None else now).date()
    hour = f"{d.hour} h {d.minute:02d}"
    if d.date() == today: return f"aujourd'hui à {hour}"
    if d.date() == today - datetime.timedelta(days=1): return f"hier à {hour}"
    return f"le {d:%d/%m} à {hour}"


def size_text(n):
    """2 834 000 octets → « 2,8 Mo »."""
    return f"{n / 1e6:.1f}".replace(".", ",") + " Mo"


def date_text(iso):
    """« 2026-12-24 » → « 24/12/2026 » (rien si la date est abîmée)."""
    try:
        return datetime.date.fromisoformat(iso[:10]).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return ""


class AboutMixin:
    """Version d'Athena, vérification des mises à jour, liens et licence."""

    # ------------------------------------------------------------------ état
    def init_updates(self):
        """Au lancement : affiche ce qu'on savait déjà (gardé dans athena.db), puis revérifie si c'est le moment."""
        self.upd_busy, self.upd_dl = False, None
        self.upd_kind = maj.install_kind()
        self.upd = maj.describe(maj.installed_version(), maj.saved_state())
        self.refresh_updates()
        threading.Thread(target=maj.clean_downloads, args=(maj.installed_version(),), daemon=True).start()
        if self.upd_auto_wanted() and maj.due():
            QTimer.singleShot(STARTUP_DELAY_MS, lambda: self.check_updates(auto=True))

    @staticmethod
    def upd_auto_wanted():
        prefs = engine.load_prefs()
        ui = prefs.get("ui") if isinstance(prefs.get("ui"), dict) else {}
        return ui.get("maj_auto", True) is not False

    def toggle_update_auto(self, on):
        self._save_ui_pref("maj_auto", bool(on))
        if on and not self.upd_busy and maj.due(): self.check_updates(auto=True)

    def check_updates(self, auto=False):
        if getattr(self, "upd_busy", False) or getattr(self, "upd_dl", None) or getattr(self, "upd_installing", False): return
        self.upd_busy = True; self.refresh_updates()
        current = maj.installed_version()

        def run():
            try: res = maj.check(current)
            except Exception as ex:                       # jamais d'exception jusqu'à l'interface
                print(f"[MàJ] erreur inattendue ({type(ex).__name__}).")
                res = maj.describe(current, {**maj.saved_state(), "error": "Vérification impossible (erreur inattendue)."})
            self.ui_queue.put(("call", lambda: self._updates_checked(res)))
        threading.Thread(target=run, daemon=True).start()

    def _updates_checked(self, res):
        self.upd_busy = False; self.upd = res
        self.refresh_updates()

    # ------------------------------------------------------------------ pastille de l'en-tête
    def build_update_pill(self, hl):
        """Pastille orange « Mise à jour » (cachée tant qu'aucune nouvelle version n'est connue) ; clic = onglet « À propos »."""
        self.upd_pill = Clickable(bg=ACCENT, radius=18); self.upd_pill.setFixedHeight(36)
        h = hlay(self.upd_pill, (12, 0, 14, 0), 8)
        self.upd_label = Text("Mise à jour", 14, ON_ACCENT, 600)
        h.addWidget(Icon("download", 18, ON_ACCENT)); h.addWidget(self.upd_label)
        self.upd_pill.clicked.connect(lambda: self.open_settings("apropos"))
        self.upd_pill.setVisible(False)
        hl.addWidget(self.upd_pill)

    # ------------------------------------------------------------------ onglet « À propos »
    def _page_about(self, lay):
        self.upd_busy = getattr(self, "upd_busy", False)
        card, cl = self.sv_card()
        version = maj.installed_version()
        cl.addWidget(Text(f"Athena {version}" if version else "Athena", 20, TEXT, 600))
        cl.addWidget(Text("Assistant local, vocal et écrit : tout tourne sur ton ordinateur, sauf les recherches web et les services que tu as configurés.",
                          13, TEXT_2, wrap=True))
        self.ab_status = Text("", 14, TEXT, 600, wrap=True); cl.addWidget(self.ab_status)
        self.ab_when = Text("", 12, TEXT_2, wrap=True); cl.addWidget(self.ab_when)
        self.ab_title = Text("", 14, TEXT, 600, wrap=True); cl.addWidget(self.ab_title)
        self.ab_notes = Text("", 13, TEXT_2, wrap=True); cl.addWidget(self.ab_notes)
        self.ab_hint = Text("", 12, TEXT_2, wrap=True); cl.addWidget(self.ab_hint)
        self.ab_bar = ProgressBar(); self.ab_bar_text = Text("", 12, TEXT_2)
        self.ab_cancel = self.sv_btn("Annuler", strong=False, height=32); self.ab_cancel.clicked.connect(self.cancel_update_download)
        self.ab_prog = QWidget(); pl = vlay(self.ab_prog, (0, 4, 0, 0), 6)
        pl.addWidget(self.ab_bar); pl.addWidget(row(self.ab_bar_text, None, self.ab_cancel, spacing=8))
        self.ab_prog.setVisible(False); cl.addWidget(self.ab_prog)
        self.ab_check = self.sv_btn("Vérifier maintenant", strong=False, icon="refresh")
        self.ab_check.clicked.connect(lambda: self.check_updates())
        self.ab_open = self.sv_btn("Voir la nouvelle version", icon="open_in_new")
        self.ab_open.clicked.connect(self.on_update_button)
        self.ab_page = self.sv_btn("Page de la version", strong=False, icon="open_in_new")
        self.ab_page.clicked.connect(self.open_update_page)
        cl.addWidget(row(self.ab_open, self.ab_page, self.ab_check, None, spacing=8))
        lay.addWidget(card)

        auto = Box(bg=SURFACE, border=BORDER, radius=14); al = hlay(auto, (16, 12, 16, 12), 12)
        col = QWidget(); vl = vlay(col, (0, 0, 0, 0), 2)
        vl.addWidget(Text("Vérifier au démarrage", 15, TEXT, 600))
        vl.addWidget(Text("Une fois par jour au plus. Athena demande seulement à GitHub la liste des versions publiées : rien de personnel n'est envoyé.",
                          13, TEXT_2, wrap=True))
        self.ab_auto = Switch(self.upd_auto_wanted()); self.ab_auto.toggled.connect(self.toggle_update_auto)
        al.addWidget(col, 1); al.addWidget(self.ab_auto, 0, Qt.AlignVCenter)
        lay.addWidget(auto)

        self.sv_section(lay, "LIENS")
        links = (("Aides", "help_outline", lambda: open_help()), ("Page GitHub", "open_in_new", lambda: open_url(maj.REPO_PAGE)),
                 ("Signaler un problème", "open_in_new", lambda: open_url(maj.ISSUES_PAGE)), ("Discord", "open_in_new", lambda: open_url(maj.DISCORD_PAGE)))
        btns = []
        for label, icon, act in links:
            b = self.sv_btn(label, strong=False, icon=icon); b.clicked.connect(act); btns.append(b)
        lay.addWidget(row(*btns[:2], None, spacing=8)); lay.addWidget(row(*btns[2:], None, spacing=8))

        self.sv_section(lay, "LICENCE", "Athena est un logiciel libre, sous licence GPL-3.0 (version 3 ou ultérieure) : tu peux l'utiliser, "
                        "l'étudier, le modifier et le partager, à condition de garder la même licence. Il est fourni sans aucune garantie.")
        lic = self.sv_btn("Lire la licence", strong=False, icon="open_in_new"); lic.clicked.connect(lambda: open_url(LICENSE_PAGE))
        lay.addWidget(row(lic, None))

    def open_update_page(self):
        lat = (getattr(self, "upd", None) or {}).get("latest") or {}
        open_url(lat.get("url") or maj.RELEASES_PAGE)

    # ------------------------------------------------------------------ installation de la mise à jour
    def update_action(self):
        """Ce que fait le bouton principal : « install » (exe + installateur prêt), « download » (ZIP), sinon « page »."""
        lat = (self.upd or {}).get("latest") or {}
        if not self.upd.get("available") or not lat.get("setup"): return "page"
        return {"exe": "install", "zip": "download"}.get(getattr(self, "upd_kind", "git"), "page")

    def on_update_button(self):
        act = self.update_action()
        if act == "page": self.open_update_page(); return
        if act == "download": open_url(self.upd["latest"]["setup"]["url"]); return
        if self.upd_dl: return
        if getattr(self, "pull", None):
            self.sv_say(self.ab_status, "erreur", "Un modèle est en cours de téléchargement : attends la fin avant d'installer la mise à jour."); return
        if not getattr(self.ab_open, "armed", False):            # 1er clic : on demande confirmation
            self.ab_open.armed = True; self.ab_open.label.setText("Clique encore : fermer Athena et installer")
            def reset():
                if getattr(self.ab_open, "armed", False): self.ab_open.armed = False; self.refresh_updates()
            QTimer.singleShot(CONFIRM_MS, reset)
            return
        self.ab_open.armed = False
        self.start_update_install()

    def start_update_install(self):
        setup = dict(self.upd["latest"]["setup"])
        cancel = threading.Event()
        self.upd_dl = {"cancel": cancel, "got": 0, "total": setup.get("size") or 0, "last": 0.0}
        self.refresh_updates()
        print(f"[MàJ] téléchargement de l'installateur {self.upd['latest']['version']}…")

        def progress(got, total):
            st = self.upd_dl
            if not st: return
            st["got"], st["total"] = got, total
            now = time.monotonic()
            if now - st["last"] >= 0.15:
                st["last"] = now; self.ui_queue.put(("call", self.refresh_update_progress))

        def run():
            try:
                path, err = maj.download_setup(setup, progress=progress, cancel=cancel), ""
            except maj.MajError as ex:
                path, err = None, str(ex)
            except Exception as ex:
                path, err = None, f"Téléchargement impossible (erreur inattendue : {type(ex).__name__})."
            self.ui_queue.put(("call", lambda: self._update_downloaded(path, err)))
        threading.Thread(target=run, daemon=True).start()

    def cancel_update_download(self):
        if self.upd_dl: self.upd_dl["cancel"].set()

    def refresh_update_progress(self):
        st = self.upd_dl
        if not st or not hasattr(self, "ab_bar"): return
        got, total = st["got"], st["total"]
        self.ab_bar.set_value(got / total if total else 0)
        self.ab_bar_text.setText(f"{size_text(got)} / {size_text(total)} · {int(got * 100 / total)} %" if total else size_text(got))

    def _update_downloaded(self, path, err):
        self.upd_dl = None
        if not path:
            print(f"[MàJ] installation annulée : {err}")
            self.refresh_updates()
            self.sv_say(self.ab_status, "erreur", err)
            return
        try:
            maj.launch_installer(path)
        except Exception as ex:
            print(f"[MàJ] installateur non lancé ({type(ex).__name__}).")
            self.refresh_updates()
            self.sv_say(self.ab_status, "erreur", "Impossible de lancer l'installateur : télécharge-le depuis la page de la version.")
            return
        self.upd_installing = True
        self.refresh_updates()
        QTimer.singleShot(800, self.shutdown)                  # l'installateur attend la fermeture d'Athena, puis la rouvre

    def refresh_updates(self):
        """Pastille de l'en-tête + onglet « À propos » d'après self.upd (et self.upd_busy)."""
        if not hasattr(self, "upd"): return
        u, busy = self.upd, getattr(self, "upd_busy", False)
        lat = u.get("latest") or {}
        if hasattr(self, "upd_pill"):
            shown = bool(u.get("available"))
            if shown: self.upd_pill.setToolTip(f"Athena {lat.get('version')} est disponible : clique pour voir les nouveautés")
            self.upd_pill.setVisible(shown); self.fit_header()        # fit_header recalcule aussi sa largeur
        if not hasattr(self, "ab_status"): return
        dl, installing = getattr(self, "upd_dl", None), getattr(self, "upd_installing", False)
        if installing:
            status, color = "Installateur vérifié. Athena se ferme, installe la mise à jour puis se rouvre toute seule (une minute environ).", ACCENT
        elif dl:
            status, color = f"Téléchargement de l'installateur d'Athena {lat.get('version')}…", ACCENT
        elif busy:
            status, color = "Vérification en cours…", TEXT_2
        elif u.get("available"):
            status, color = f"Athena {lat.get('version')} est disponible (tu as la {u.get('current')}).", ACCENT
        elif not u.get("current"):
            status, color = "Version installée inconnue (README introuvable) : impossible de comparer.", TEXT_2
        elif u.get("error"):
            status, color = u["error"], VEILLE_FIT_COLORS["no"]
        elif lat:
            status, color = "Athena est à jour.", VEILLE_FIT_COLORS["ok"]
        else:
            status, color = "Pas encore vérifié.", TEXT_2
        self.ab_status.setText(status); self.ab_status.set_color(color)
        when = when_text(u.get("checked")) if u.get("checked") else ""
        extra = f" Dernière version publiée : {lat.get('version')}." if lat and not u.get("available") else ""
        self.ab_when.setText(f"Dernière vérification : {when}.{extra}" if when else "")
        self.ab_when.setVisible(bool(when) and not busy)
        notes = maj.clean_notes(lat.get("notes")) if u.get("available") else ""
        title = lat.get("name") or (f"Athena {lat.get('version')}" if lat else "")
        pub = date_text(lat.get("published"))
        self.ab_title.setText(f"{title} · publiée le {pub}" if pub else title)
        self.ab_title.setVisible(bool(u.get("available")) and not busy)
        self.ab_notes.setText(notes); self.ab_notes.setVisible(bool(notes) and not busy)
        act, kind = self.update_action(), getattr(self, "upd_kind", "git")
        if not getattr(self.ab_open, "armed", False):
            self.ab_open.label.setText({"install": "Installer la mise à jour", "download": "Télécharger l'installateur"}.get(act, "Voir la nouvelle version"))
        for ic in self.ab_open.findChildren(Icon): ic.set_icon("open_in_new" if act == "page" else "download")
        avail = bool(u.get("available")) and not busy and not installing
        self.ab_open.setVisible(avail and not dl)
        self.ab_open.setEnabled(not dl)
        self.ab_page.setVisible(avail and not dl and act != "page")
        hint = ""
        if kind == "git":
            hint = "Installation de développement (dossier Git) : elle se met à jour avec Git, pas avec l'installateur."
        elif kind == "linux":
            hint = ("Sous Linux, la mise à jour ne s'installe pas toute seule : télécharge le code de la nouvelle version (archive ZIP), "
                    f"décompresse-le à la place de l'ancien dans {maj.ROOT_DIR}, puis relance install.sh. "
                    "Tes réglages, discussions, clés et modèles sont gardés." if avail else "")
        elif avail and not lat.get("setup"):
            hint = "L'installateur de cette version n'est pas encore prêt (GitHub le fabrique dans les minutes qui suivent sa publication) : réessaie un peu plus tard."
        elif avail and act == "install":
            size = (lat.get("setup") or {}).get("size")
            hint = (f"Athena télécharge l'installateur{f' ({size_text(size)})' if size else ''}, vérifie qu'il est intact, se ferme, installe la mise à jour "
                    "puis se rouvre. Tes réglages, discussions, clés et modèles sont gardés.")
        elif avail and act == "download":
            hint = (f"Athena a été installée avec Installer.bat : lance le nouvel installateur et choisis ce dossier ({maj.ROOT_DIR}). "
                    "Tes réglages, discussions, clés et modèles sont gardés.")
        self.ab_hint.setText(hint); self.ab_hint.setVisible(bool(hint) and not installing)
        self.ab_prog.setVisible(bool(dl))
        if dl: self.refresh_update_progress()
        self.ab_check.label.setText("Vérification…" if busy else "Vérifier maintenant")
        self.ab_check.setVisible(not dl and not installing)
        self.ab_check.setEnabled(not busy)
