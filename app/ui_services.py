"""Onglet « Clés et services » des réglages et accueil du premier lancement (interface Qt d'Athena).

Ajoutés à la fenêtre principale (ui_qt.AthenaWindow) sous forme de « mixins » : ils utilisent ses outils (file de messages,
champs, boutons…). Tout ce qui enregistre ou essaie une clé est dans services.py (sans interface) ; les essais passent par
Internet, ils tournent donc dans un fil à part et la réponse revient par la file de messages (type « call »).
Jamais une clé entière à l'écran ni dans le journal.
"""
import os
import threading

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import QLabel, QLineEdit, QStackedWidget, QWidget

import engine
import meteo
import services
from qtkit import *

HELP_PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "aide.html")
LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "athena-qt.png")
STATE_COLORS = {"ok": VEILLE_FIT_COLORS["ok"], "reserve": VEILLE_FIT_COLORS["limit"], "erreur": VEILLE_FIT_COLORS["no"], "info": TEXT_2}
SOURCE_TEXT = {"athena": "gardée dans Athena (chiffrée)", "windows": "variable de Windows (setx)",
               "illisible": "illisible ici (chiffrée sur un autre PC ou une autre session) : saisis-la de nouveau"}
DEFAULT_AUDIO = "__defaut__"


def open_url(url):
    """Ouvre une adresse web dans le navigateur (http et https seulement)."""
    if str(url).lower().startswith(("http://", "https://")): QDesktopServices.openUrl(QUrl(url))


def open_help(anchor=""):
    if not os.path.isfile(HELP_PAGE): return False
    url = QUrl.fromLocalFile(HELP_PAGE)
    if anchor: url.setFragment(anchor)
    QDesktopServices.openUrl(url)
    return True


class ServicesMixin:
    """Onglet « Clés et services » : clés d'API, SearXNG, boîtes mail, agenda Google."""

    # ------------------------------------------------------------------ petits outils
    def sv_run(self, work, done):
        """`work()` dans un fil (Internet), puis `done(résultat)` dans l'interface."""
        def run():
            try: res = work()
            except Exception as e: res = services.result("erreur", f"Erreur inattendue ({type(e).__name__}).")
            self.ui_queue.put(("call", lambda: done(res)))
        threading.Thread(target=run, daemon=True).start()

    def sv_btn(self, label, strong=True, icon=None, height=38):
        b = Clickable(bg=ACCENT if strong else None, border=None if strong else "#5A5F67", radius=height // 2); b.setFixedHeight(height)
        h = hlay(b, (14 if icon else 16, 0, 16, 0), 6)
        if icon: h.addWidget(Icon(icon, 17, ON_ACCENT if strong else ACCENT))
        tx = Text(label, 13, ON_ACCENT if strong else TEXT, 600); h.addWidget(tx)
        b.label = tx
        return b

    def sv_field(self, placeholder, secret=False, max_len=400):
        f = QLineEdit(); f.setMaxLength(max_len); f.setStyleSheet(self._input_css()); f.setFixedHeight(38)
        f.setPlaceholderText(placeholder)
        if secret: f.setEchoMode(QLineEdit.Password)
        return f

    @staticmethod
    def sv_say(label, state, text):
        label.set_color(STATE_COLORS.get(state, TEXT_2)); label.setText(text); label.setVisible(bool(text))

    def sv_card(self):
        card = Box(bg=SURFACE, border=BORDER, radius=14)
        return card, vlay(card, (16, 14, 16, 14), 8)

    @staticmethod
    def sv_section(lay, title, help_=""):
        lay.addSpacing(6)
        lay.addWidget(Text(title, 12, TEXT_2, 600))
        if help_: lay.addWidget(Text(help_, 13, TEXT_2, wrap=True))

    def sv_confirm(self, btn, label, action):
        """Deux clics pour supprimer : le 1er change le texte, le 2e (dans les 5 secondes) agit."""
        if getattr(btn, "armed", False):
            btn.armed = False; btn.label.setText(label); action(); return
        btn.armed = True; btn.label.setText("Clique encore pour confirmer"); btn.label.set_color(STATE_COLORS["erreur"])
        def reset():
            if getattr(btn, "armed", False):
                btn.armed = False; btn.label.setText(label); btn.label.set_color(TEXT)
        QTimer.singleShot(5000, reset)

    def sv_after_change(self):
        """Une clé a changé : les compteurs du haut sont relus (en arrière-plan) et les menus de la messagerie mis à jour."""
        a = self.assistant
        def work():
            try:
                import recherche
                recherche.tavily_refresh_usage()             # crédits Tavily relus (gratuit) : l'encart du haut se met à jour
            except Exception: pass
            if a is not None:
                for name in ("_emit_tavily", "_emit_usage"):
                    try: getattr(a, name)()
                    except Exception: pass
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------ la page
    def _page_services(self, lay):
        self.sv_keys, self.sv_mail_edit = {}, None
        lay.addWidget(Text("Les clés et mots de passe des services qu'Athena utilise. Ils sont gardés chiffrés sur ce PC : seul ton compte Windows "
                           "peut les relire. Chaque clé est essayée avant d'être enregistrée, et elle sert tout de suite, sans relancer Athena.", 14, TEXT_2, wrap=True))
        guide = self.sv_btn("Guide pas à pas (créer ses clés)", strong=False, icon="help_outline", height=34)
        guide.clicked.connect(lambda: open_help("services") or self.flash_hint("La page d'aide est introuvable (assets\\aide.html)."))
        lay.addWidget(row(guide, None))
        self.sv_section(lay, "RECHERCHE WEB", "Une clé Tavily suffit pour commencer. Avec plusieurs services, Athena les interroge ensemble et mélange les sources.")
        for sid in ("tavily", "brave"): lay.addWidget(self._sv_key_card(services.key_spec(sid)))
        self.sv_section(lay, "OFFRES D'EMPLOI", "Sans clé Jooble, les offres sont cherchées sur le web.")
        lay.addWidget(self._sv_key_card(services.key_spec("jooble")))
        self.sv_section(lay, "BOÎTES MAIL", "Pour « résume mes mails ». Athena lit en lecture seule : rien n'est marqué lu, rien n'est envoyé ni supprimé.")
        self._sv_mail_section(lay)
        self.sv_section(lay, "AGENDA GOOGLE", "Pour « j'ai quoi de prévu aujourd'hui ? ». Lecture seule de tes agendas.")
        self._sv_agenda_section(lay)
        self.sv_section(lay, "AVANCÉ", "Seulement si tu as ton propre serveur de recherche, ou pour le compteur officiel de Brave.")
        self._sv_searx_card(lay)
        lay.addWidget(self._sv_key_card(services.key_spec("brave_admin")))
        lay.addWidget(Text("Une clé créée avant avec setx ou Configurer.bat continue de marcher ; une clé enregistrée ici passe avant elle.", 12, TEXT_2, wrap=True))

    def refresh_services(self):
        for sid in self.sv_keys: self._sv_key_refresh(sid)
        self._sv_searx_refresh(); self._sv_mail_refresh(); self._sv_agenda_refresh()

    # ------------------------------------------------------------------ cartes des clés d'API
    def _sv_key_card(self, spec):
        sid = spec["id"]
        card, cl = self.sv_card()
        top = QWidget(); tl = hlay(top, (0, 0, 0, 0), 8)
        tl.addWidget(Text(spec["name"], 16, TEXT, 600))
        tag = Box(bg=SURFACE_2, radius=9); hlay(tag, (8, 2, 8, 2)).addWidget(Text(spec["role"], 11, TEXT_2, 600)); tl.addWidget(tag, 0, Qt.AlignVCenter)
        tl.addStretch(1)
        status = Text("", 13, TEXT_2); tl.addWidget(status)
        cl.addWidget(top)
        cl.addWidget(Text(spec["help"], 13, TEXT_2, wrap=True))
        line = QWidget(); ll = hlay(line, (0, 0, 0, 0), 8)
        field = self.sv_field("Colle ta clé ici", secret=True)
        save = self.sv_btn("Enregistrer et tester")
        field.returnPressed.connect(lambda s=sid: self.sv_save_key(s)); save.clicked.connect(lambda s=sid: self.sv_save_key(s))
        ll.addWidget(field, 1); ll.addWidget(save)
        cl.addWidget(line)
        create = self.sv_btn("Créer une clé", strong=False, icon="open_in_new", height=32)
        create.clicked.connect(lambda u=spec["link"]: open_url(u))
        delete = self.sv_btn("Supprimer la clé", strong=False, icon="delete_outline", height=32)
        delete.clicked.connect(lambda s=sid, b=delete: self.sv_confirm(b, "Supprimer la clé", lambda: self.sv_delete_key(s)))
        cost = Text(spec["cost"], 12, TEXT_2)
        cl.addWidget(row(create, delete, 4, cost, None, spacing=8))
        msg = Text("", 13, TEXT_2, wrap=True); msg.hide(); cl.addWidget(msg)
        if spec.get("counter"):
            sw = Switch(self.show_tavily if sid == "tavily" else self.show_brave)
            sw.toggled.connect(self.toggle_tavily if sid == "tavily" else self.toggle_brave)
            if sid == "tavily": self.tavily_switch = sw
            else: self.brave_switch = sw
            sl = QWidget(); sh = hlay(sl, (0, 4, 0, 0), 12)
            col = QWidget(); vl = vlay(col, (0, 0, 0, 0), 1)
            vl.addWidget(Text("Compteur en haut de la fenêtre", 14, TEXT, 600))
            vl.addWidget(Text("Les crédits Tavily utilisés ce mois-ci." if sid == "tavily" else
                              "Les requêtes Brave du mois. Masqué tout seul si tu n'utilises pas Brave.", 12, TEXT_2, wrap=True))
            sh.addWidget(col, 1); sh.addWidget(sw, 0, Qt.AlignVCenter)
            sep = Box(border=BORDER, sides="t"); sep.setFixedHeight(1); cl.addWidget(sep); cl.addWidget(sl)
        self.sv_keys[sid] = {"status": status, "field": field, "save": save, "delete": delete, "msg": msg, "busy": False, "name": spec["name"]}
        return card

    def _sv_key_refresh(self, sid):
        w = self.sv_keys[sid]
        st = services.key_status(sid)
        src = st["source"]
        if src in ("athena", "windows"):
            w["status"].setText(f"● Définie  {st['masked']}"); w["status"].set_color(STATE_COLORS["ok"]); w["status"].setToolTip(SOURCE_TEXT[src])
        elif src == "illisible":
            w["status"].setText("● Illisible"); w["status"].set_color(STATE_COLORS["reserve"]); w["status"].setToolTip(SOURCE_TEXT[src])
        else:
            w["status"].setText("Aucune clé"); w["status"].set_color(TEXT_2); w["status"].setToolTip("")
        w["delete"].setVisible(src is not None)
        w["field"].setPlaceholderText("Colle une nouvelle clé pour la remplacer" if src in ("athena", "windows") else "Colle ta clé ici")

    def sv_save_key(self, sid, done=None):
        w = self.sv_keys[sid]
        value = w["field"].text()
        if w["busy"]: return
        if not value.strip():
            self.sv_say(w["msg"], "erreur", "Colle d'abord la clé dans le champ."); return
        w["busy"] = True; w["save"].label.setText("Essai…")
        self.sv_say(w["msg"], "info", f"Essai de la clé auprès de {w['name']}…")

        def finished(res):
            w["busy"] = False; w["save"].label.setText("Enregistrer et tester")
            self.sv_say(w["msg"], res["state"], res["message"])
            if res["saved"]:
                w["field"].clear(); self.sv_after_change()
            self._sv_key_refresh(sid)
            if done: done(res)
        self.sv_run(lambda: services.save_key(sid, value), finished)

    def sv_delete_key(self, sid):
        w = self.sv_keys[sid]
        res = services.delete_key(sid)
        self.sv_say(w["msg"], res["state"], res["message"])
        if sid == "tavily": self.brave_state["tavily"] = None; self.refresh_brave()      # plus de clé : plus d'encart Tavily
        self._sv_key_refresh(sid); self.sv_after_change()

    # ------------------------------------------------------------------ SearXNG
    def _sv_searx_card(self, lay):
        card, cl = self.sv_card()
        top = QWidget(); tl = hlay(top, (0, 0, 0, 0), 8)
        tl.addWidget(Text("SearXNG", 16, TEXT, 600)); tl.addStretch(1)
        self.sx_status = Text("", 13, TEXT_2); tl.addWidget(self.sx_status)
        cl.addWidget(top)
        cl.addWidget(Text("Ton propre moteur de recherche, hébergé sur un serveur. Si ce nom ne te dit rien, tu n'en as pas besoin.", 13, TEXT_2, wrap=True))
        self.sx_url = self.sv_field("Adresse, par exemple https://recherche.mondomaine.fr", max_len=300)
        self.sx_user = self.sv_field("Utilisateur", max_len=100)
        self.sx_pwd = self.sv_field("Mot de passe", secret=True, max_len=200)
        cl.addWidget(self.sx_url)
        two = QWidget(); th = hlay(two, (0, 0, 0, 0), 8); th.addWidget(self.sx_user, 1); th.addWidget(self.sx_pwd, 1); cl.addWidget(two)
        self.sx_save = self.sv_btn("Enregistrer et tester"); self.sx_save.clicked.connect(self.sv_save_searx)
        self.sx_remove = self.sv_btn("Retirer SearXNG", strong=False, icon="delete_outline", height=32)
        self.sx_remove.clicked.connect(lambda: self.sv_confirm(self.sx_remove, "Retirer SearXNG", self.sv_remove_searx))
        cl.addWidget(row(self.sx_save, self.sx_remove, None, spacing=8))
        self.sx_msg = Text("", 13, TEXT_2, wrap=True); self.sx_msg.hide(); cl.addWidget(self.sx_msg)
        self.sx_busy = False
        lay.addWidget(card)

    def _sv_searx_refresh(self):
        st = services.searx_status()
        on = bool(st["url"] and st["password"] in ("athena", "windows"))
        self.sx_status.setText("● Configuré" if on else ("Mot de passe manquant" if st["url"] else "Non utilisé"))
        self.sx_status.set_color(STATE_COLORS["ok"] if on else TEXT_2)
        if not self.sx_url.hasFocus(): self.sx_url.setText(st["url"])
        if not self.sx_user.hasFocus(): self.sx_user.setText(st["user"] if st["url"] else "")
        self.sx_pwd.setPlaceholderText("Mot de passe (laisse vide pour garder l'actuel)" if st["password"] in ("athena", "windows") else "Mot de passe")
        self.sx_remove.setVisible(bool(st["url"] or st["password"]))

    def sv_save_searx(self):
        if self.sx_busy: return
        url, user, pwd = self.sx_url.text(), self.sx_user.text(), self.sx_pwd.text()
        self.sx_busy = True; self.sx_save.label.setText("Essai…"); self.sv_say(self.sx_msg, "info", "Essai du serveur…")

        def finished(res):
            self.sx_busy = False; self.sx_save.label.setText("Enregistrer et tester")
            self.sv_say(self.sx_msg, res["state"], res["message"])
            if res["saved"]: self.sx_pwd.clear(); self.sv_after_change()
            self._sv_searx_refresh()
        self.sv_run(lambda: services.save_searx(url, user, pwd), finished)

    def sv_remove_searx(self):
        res = services.remove_searx()
        self.sv_say(self.sx_msg, res["state"], res["message"]); self._sv_searx_refresh(); self.sv_after_change()

    # ------------------------------------------------------------------ boîtes mail
    def _sv_mail_section(self, lay):
        self.ml_list_w = QWidget(); self.ml_list = vlay(self.ml_list_w, (0, 0, 0, 0), 8); lay.addWidget(self.ml_list_w)
        self.ml_add = self.sv_btn("Ajouter une boîte", icon="add"); self.ml_add.clicked.connect(lambda: self.sv_mail_form(None))
        lay.addWidget(row(self.ml_add, None))
        self.ml_form, fl = self.sv_card()
        self.ml_title = Text("Nouvelle boîte", 16, TEXT, 600); fl.addWidget(self.ml_title)
        self.ml_preset = NoWheelCombo(); self.ml_preset.setStyleSheet(self._combo_css("7px 10px")); self.ml_preset.setFocusPolicy(Qt.StrongFocus)
        for key, p in services.MAIL_PRESETS.items(): self.ml_preset.addItem(p["label"], key)
        self.ml_preset.currentIndexChanged.connect(self._sv_preset_changed)
        fl.addWidget(self._label("Fournisseur")); fl.addWidget(self.ml_preset)
        self.ml_help = Text("", 13, TEXT_2, wrap=True); fl.addWidget(self.ml_help)
        self.ml_nom = self.sv_field("Nom affiché, par exemple Gmail", max_len=40)
        self.ml_user = self.sv_field("Adresse de connexion (souvent ton adresse mail)", max_len=200)
        self.ml_pwd = self.sv_field("Mot de passe", secret=True, max_len=200)
        for label, f in (("Nom", self.ml_nom), ("Adresse", self.ml_user), ("Mot de passe", self.ml_pwd)):
            fl.addWidget(self._label(label)); fl.addWidget(f)
        self.ml_server = self.sv_field("Serveur IMAP, par exemple imap.exemple.fr", max_len=253)
        self.ml_port = self.sv_field("993", max_len=5); self.ml_port.setFixedWidth(90)
        self.ml_sec = NoWheelCombo(); self.ml_sec.setStyleSheet(self._combo_css("7px 10px")); self.ml_sec.setFocusPolicy(Qt.StrongFocus)
        self.ml_sec.addItem("SSL", "ssl"); self.ml_sec.addItem("STARTTLS", "starttls")
        self.ml_tech = QWidget(); tl = vlay(self.ml_tech, (0, 0, 0, 0), 6)
        tl.addWidget(self._label("Serveur, port et sécurité"))
        line = QWidget(); lh = hlay(line, (0, 0, 0, 0), 8); lh.addWidget(self.ml_server, 1); lh.addWidget(self.ml_port); lh.addWidget(self.ml_sec)
        tl.addWidget(line); fl.addWidget(self.ml_tech)
        self.ml_save = self.sv_btn("Enregistrer et tester"); self.ml_save.clicked.connect(self.sv_save_mail)
        cancel = self.sv_btn("Annuler", strong=False, height=38); cancel.clicked.connect(self.sv_close_mail_form)
        fl.addWidget(row(self.ml_save, cancel, None, spacing=8))
        self.ml_msg = Text("", 13, TEXT_2, wrap=True); self.ml_msg.hide(); fl.addWidget(self.ml_msg)
        self.ml_form.hide(); self.ml_busy = False
        lay.addWidget(self.ml_form)
        self.ml_note = Text("", 13, TEXT_2, wrap=True); self.ml_note.hide(); lay.addWidget(self.ml_note)

    def _sv_mail_refresh(self):
        self._clear(self.ml_list)
        accs = services.accounts()
        if not accs:
            self.ml_list.addWidget(Text("Aucune boîte pour l'instant.", 14, TEXT_2))
        for a in accs:
            card = Box(bg=SURFACE, border=BORDER, radius=14); h = hlay(card, (16, 10, 10, 10), 10)
            h.addWidget(Icon("mail_outline", 20, ACCENT))
            col = QWidget(); vl = vlay(col, (0, 0, 0, 0), 1)
            vl.addWidget(Text(str(a["nom"] or ""), 15, TEXT, 600))
            pwd = {"athena": "mot de passe enregistré", "windows": "mot de passe (variable de Windows)",
                   "illisible": "mot de passe illisible : à saisir de nouveau"}.get(a["password"], "mot de passe manquant")
            vl.addWidget(Text(f"{a['utilisateur']} · {a['serveur']} · {pwd}", 12, TEXT_2 if a["password"] in ("athena", "windows") else STATE_COLORS["reserve"], wrap=True))
            h.addWidget(col, 1)
            edit = IconButton("edit_outlined", 20, TEXT_2, 36, "Modifier"); edit.clicked.connect(lambda c=a["id"]: self.sv_mail_form(c))
            dele = self.sv_btn("Retirer", strong=False, height=32)
            dele.clicked.connect(lambda c=a["id"], b=dele: self.sv_confirm(b, "Retirer", lambda: self.sv_delete_mail(c)))
            h.addWidget(edit); h.addWidget(dele)
            self.ml_list.addWidget(card)

    def _sv_preset_changed(self, *_):
        p = services.MAIL_PRESETS.get(self.ml_preset.currentData()) or services.MAIL_PRESETS["autre"]
        self.ml_help.setText(p["help"])
        if self.ml_preset.currentData() != "autre" or not self.ml_server.text():
            self.ml_server.setText(p["serveur"]); self.ml_port.setText(str(p["port"]))
            self.ml_sec.setCurrentIndex(max(0, self.ml_sec.findData(p["securite"])))
        if not self.ml_nom.text() or self.ml_nom.text() in [q["label"] for q in services.MAIL_PRESETS.values()] + ["Proton"]:
            self.ml_nom.setText("" if self.ml_preset.currentData() == "autre" else ("Proton" if self.ml_preset.currentData() == "proton" else p["label"]))
        self.ml_tech.setVisible(self.ml_preset.currentData() == "autre" or self.sv_mail_edit is not None)

    def sv_mail_form(self, cid):
        self.sv_mail_edit = cid
        acc = next((a for a in services.accounts() if a["id"] == cid), None) if cid is not None else None
        self.ml_title.setText(f"Modifier « {acc['nom']} »" if acc else "Nouvelle boîte")
        for f in (self.ml_nom, self.ml_user, self.ml_pwd, self.ml_server, self.ml_port): f.clear()
        self.ml_preset.blockSignals(True)
        if acc:
            key = next((k for k, p in services.MAIL_PRESETS.items() if p["serveur"] and p["serveur"] == acc["serveur"]), "autre")
            self.ml_preset.setCurrentIndex(max(0, self.ml_preset.findData(key)))
            self.ml_nom.setText(str(acc["nom"] or "")); self.ml_user.setText(str(acc["utilisateur"] or ""))
            self.ml_server.setText(str(acc["serveur"] or "")); self.ml_port.setText(str(acc["port"] or 993))
            self.ml_sec.setCurrentIndex(max(0, self.ml_sec.findData(acc["securite"])))
            self.ml_help.setText(services.MAIL_PRESETS[key]["help"]); self.ml_tech.show()
            self.ml_pwd.setPlaceholderText("Mot de passe (laisse vide pour garder l'actuel)")
        else:
            self.ml_preset.setCurrentIndex(0); self.ml_pwd.setPlaceholderText("Mot de passe")
        self.ml_preset.blockSignals(False)
        if not acc: self._sv_preset_changed()
        self.ml_msg.hide(); self.ml_note.hide()
        self.ml_form.show(); self.ml_add.hide()
        (self.ml_user if acc else self.ml_nom).setFocus()

    def sv_close_mail_form(self):
        self.ml_form.hide(); self.ml_add.show(); self.sv_mail_edit = None
        self.ml_pwd.clear()

    def sv_save_mail(self):
        if self.ml_busy: return
        fields = {"nom": self.ml_nom.text(), "utilisateur": self.ml_user.text(), "serveur": self.ml_server.text(),
                  "port": self.ml_port.text(), "securite": self.ml_sec.currentData()}
        cid, pwd = self.sv_mail_edit, self.ml_pwd.text()
        self.ml_busy = True; self.ml_save.label.setText("Connexion…"); self.sv_say(self.ml_msg, "info", "Essai de connexion à la boîte (lecture seule)…")

        def finished(res):
            self.ml_busy = False; self.ml_save.label.setText("Enregistrer et tester")
            if res["saved"]:
                self.sv_close_mail_form(); self._sv_mail_refresh()
                self.sv_say(self.ml_note, res["state"], res["message"])
            else:
                self.sv_say(self.ml_msg, res["state"], res["message"])
        self.sv_run(lambda: services.save_account(cid, fields, pwd), finished)

    def sv_delete_mail(self, cid):
        res = services.delete_account(cid)
        if self.sv_mail_edit == cid: self.sv_close_mail_form()
        self._sv_mail_refresh(); self.sv_say(self.ml_note, res["state"], res["message"])

    # ------------------------------------------------------------------ agenda Google
    def _sv_agenda_section(self, lay):
        card, cl = self.sv_card()
        top = QWidget(); tl = hlay(top, (0, 0, 0, 0), 8)
        tl.addWidget(Text("Google Agenda", 16, TEXT, 600)); tl.addStretch(1)
        self.ag_status = Text("", 13, TEXT_2); tl.addWidget(self.ag_status)
        cl.addWidget(top)
        cl.addWidget(Text("Il faut d'abord créer deux clés gratuites dans la console Google Cloud (un « ID client » de type « Application de bureau ») : "
                          "le guide pas à pas explique tout. Ensuite, un clic suffit pour connecter ton agenda.", 13, TEXT_2, wrap=True))
        self.ag_id = self.sv_field("ID client (se termine par .apps.googleusercontent.com)", max_len=200)
        self.ag_secret = self.sv_field("Code secret du client", secret=True, max_len=200)
        cl.addWidget(self.ag_id); cl.addWidget(self.ag_secret)
        self.ag_keys_btn = self.sv_btn("Enregistrer les clés", strong=False, height=36); self.ag_keys_btn.clicked.connect(self.sv_save_google_keys)
        console = self.sv_btn("Console Google Cloud", strong=False, icon="open_in_new", height=32); console.clicked.connect(lambda: open_url(services.GOOGLE_LINK))
        guide = self.sv_btn("Guide pas à pas", strong=False, icon="help_outline", height=32)
        guide.clicked.connect(lambda: open_help("agenda") or self.flash_hint("La page d'aide est introuvable (assets\\aide.html)."))
        cl.addWidget(row(self.ag_keys_btn, console, guide, None, spacing=8))
        sep = Box(border=BORDER, sides="t"); sep.setFixedHeight(1); cl.addWidget(sep)
        self.ag_connect = self.sv_btn("Connecter mon agenda Google", icon="event"); self.ag_connect.clicked.connect(self.sv_connect_agenda)
        self.ag_forget = self.sv_btn("Oublier l'accès", strong=False, icon="logout", height=32)
        self.ag_forget.clicked.connect(lambda: self.sv_confirm(self.ag_forget, "Oublier l'accès", self.sv_forget_agenda))
        cl.addWidget(row(self.ag_connect, self.ag_forget, None, spacing=8))
        self.ag_msg = Text("", 13, TEXT_2, wrap=True); self.ag_msg.hide(); cl.addWidget(self.ag_msg)
        self.ag_busy = False
        lay.addWidget(card)

    def _sv_agenda_refresh(self):
        st = services.agenda_status()
        if st["connected"] and st["keys"]: text, color = "● Connecté", STATE_COLORS["ok"]
        elif st["keys"]: text, color = "Clés enregistrées, pas encore connecté", STATE_COLORS["reserve"]
        else: text, color = "Non utilisé", TEXT_2
        self.ag_status.setText(text); self.ag_status.set_color(color)
        self.ag_id.setPlaceholderText("ID client enregistré (colle-en un autre pour le remplacer)" if st["keys"] else "ID client (se termine par .apps.googleusercontent.com)")
        self.ag_secret.setPlaceholderText("Code secret enregistré (laisse vide pour le garder)" if st["keys"] else "Code secret du client")
        self.ag_connect.label.setText("Reconnecter mon agenda Google" if st["connected"] else "Connecter mon agenda Google")
        self.ag_connect.setVisible(st["keys"]); self.ag_forget.setVisible(st["connected"])

    def sv_save_google_keys(self):
        res = services.save_google_keys(self.ag_id.text(), self.ag_secret.text())
        self.sv_say(self.ag_msg, res["state"], res["message"])
        if res["saved"]: self.ag_id.clear(); self.ag_secret.clear()
        self._sv_agenda_refresh()

    def sv_connect_agenda(self):
        if self.ag_busy: return
        self.ag_busy = True; self.ag_connect.label.setText("En attente du navigateur…")
        self.sv_say(self.ag_msg, "info", "Ton navigateur s'ouvre : connecte-toi à Google et accepte (lecture seule de tes agendas). "
                    "Si Google affiche « application non validée » : Paramètres avancés, puis continuer (c'est ton application). Tu as 4 minutes.")

        def finished(res):
            self.ag_busy = False
            self.sv_say(self.ag_msg, res["state"], res["message"]); self._sv_agenda_refresh()
        self.sv_run(lambda: services.connect_agenda(log=lambda *_: None), finished)

    def sv_forget_agenda(self):
        res = services.disconnect_agenda()
        self.sv_say(self.ag_msg, res["state"], res["message"]); self._sv_agenda_refresh()


class OnboardingMixin:
    """Accueil du premier lancement : 4 écrans (bienvenue, ville, micro et sortie, recherche web), « Suivant » ou « Passer ».
    Affiché une seule fois ; tout reste modifiable dans ⚙ Réglages."""
    WZ_STEPS = 4

    def onboarding_needed(self):
        prefs = engine.load_prefs()
        ui = prefs.get("ui") if isinstance(prefs.get("ui"), dict) else {}
        if ui.get("accueil"): return False
        if self.audio_confirmed and services.search_ready():         # déjà réglé (installation d'avant, Configurer.bat) : jamais affiché
            self._save_ui_pref("accueil", True); return False
        return True

    def maybe_show_onboarding(self):
        if self.onboarding_needed(): self.show_onboarding()

    def _build_onboarding(self):
        self.wz = QWidget(self); self.wz.setObjectName("wz"); self.wz.hide()
        self.wz.setStyleSheet("QWidget#wz { background: rgba(18, 19, 21, 215); }")
        self.wz.setAttribute(Qt.WA_StyledBackground, True)
        outer = vlay(self.wz); outer.addStretch(1)
        self.wz_box = ModalBox(bg=PANEL, border=BORDER, radius=18)
        bl = vlay(self.wz_box, (30, 26, 30, 22), 14)
        self.wz_stack = QStackedWidget(); bl.addWidget(self.wz_stack, 1)
        for build in (self._wz_page_hello, self._wz_page_place, self._wz_page_audio, self._wz_page_search):
            page = QWidget(); pl = vlay(page, (0, 0, 0, 0), 12); build(pl); pl.addStretch(1); self.wz_stack.addWidget(page)
        foot = QWidget(); fh = hlay(foot, (0, 0, 0, 0), 10)
        self.wz_dots = Text("", 13, TEXT_2); fh.addWidget(self.wz_dots)
        self.wz_skip = Clickable(radius=16); self.wz_skip.setFixedHeight(34)
        hlay(self.wz_skip, (12, 0, 12, 0)).addWidget(Text("Passer l'accueil", 13, TEXT_2, 500)); self.wz_skip.clicked.connect(self.finish_onboarding)
        fh.addWidget(self.wz_skip); fh.addStretch(1)
        self.wz_back = self.sv_btn("Retour", strong=False, icon="arrow_back"); self.wz_back.clicked.connect(lambda: self.wz_go(-1))
        self.wz_next = self.sv_btn("Suivant", icon="arrow_forward"); self.wz_next.clicked.connect(lambda: self.wz_go(1))
        fh.addWidget(self.wz_back); fh.addWidget(self.wz_next)
        bl.addWidget(foot)
        center = QWidget(); ch = hlay(center); ch.addStretch(1); ch.addWidget(self.wz_box); ch.addStretch(1)
        outer.addWidget(center); outer.addStretch(1)

    # --- écrans
    def _wz_page_hello(self, pl):
        if os.path.isfile(LOGO):
            logo = QLabel(); logo.setFixedSize(72, 72); logo.setScaledContents(True); logo.setPixmap(QPixmap(LOGO)); pl.addWidget(logo, 0, Qt.AlignHCenter)
        pl.addWidget(Text("Bienvenue dans Athena", 24, TEXT, 600, align=Qt.AlignHCenter))
        pl.addWidget(Text("Ton assistante, qui tourne sur ton PC.", 15, TEXT_2, align=Qt.AlignHCenter))
        pl.addSpacing(6)
        for icon, line in (("chat", "Écris-lui ou parle-lui (bouton micro) : elle répond, cherche sur le web et cite ses sources."),
                           ("wb_sunny", "Météo, rappels, minuteurs, calculs, documents à résumer, routines du matin…"),
                           ("lock_outline", "Tes discussions restent sur ce PC. Seules les recherches web passent par Internet.")):
            card = Box(bg=SURFACE, border=BORDER, radius=12); h = hlay(card, (14, 10, 14, 10), 12)
            h.addWidget(Icon(icon, 22, ACCENT)); h.addWidget(Text(line, 14, TEXT, wrap=True), 1); pl.addWidget(card)
        pl.addWidget(Text("Trois réglages rapides, et c'est parti. Tout se change ensuite dans ⚙ Réglages.", 13, TEXT_2, wrap=True))

    def _wz_page_place(self, pl):
        pl.addWidget(Text("Ta ville", 22, TEXT, 600))
        pl.addWidget(Text("Pour la météo et les offres d'emploi, quand tu ne dis pas d'autre ville.", 14, TEXT_2, wrap=True))
        self.wz_place = Text("", 15, TEXT, 600, wrap=True); pl.addWidget(self.wz_place)
        line = QWidget(); lh = hlay(line, (0, 0, 0, 0), 8)
        self.wz_city = self.sv_field("Nom de ta ville, par exemple Bordeaux", max_len=80); self.wz_city.returnPressed.connect(self.wz_search_city)
        go = self.sv_btn("Chercher", icon="search"); go.clicked.connect(self.wz_search_city)
        lh.addWidget(self.wz_city, 1); lh.addWidget(go); pl.addWidget(line)
        self.wz_cities_w = QWidget(); self.wz_cities = vlay(self.wz_cities_w, (0, 0, 0, 0), 6); pl.addWidget(self.wz_cities_w)
        self.wz_city_q = ""

    def _wz_page_audio(self, pl):
        pl.addWidget(Text("Micro et haut-parleurs", 22, TEXT, 600))
        pl.addWidget(Text("Pour parler à Athena. Tu peux aussi passer cette étape et seulement écrire : on te le redemandera au premier clic sur le micro.", 14, TEXT_2, wrap=True))
        self.wz_in, self.wz_out = NoWheelCombo(), NoWheelCombo()
        for label, dd in (("Micro", self.wz_in), ("Sortie audio", self.wz_out)):
            dd.setStyleSheet(self._combo_css()); dd.setFont(make_font(14)); dd.setFocusPolicy(Qt.StrongFocus)
            pl.addWidget(self._label(label)); pl.addWidget(dd)
        test = self.sv_btn("Tester la sortie", strong=False, icon="volume_up"); test.clicked.connect(self.wz_test_output)
        pl.addWidget(row(test, None))
        self.wz_audio_msg = Text("", 13, TEXT_2, wrap=True); self.wz_audio_msg.hide(); pl.addWidget(self.wz_audio_msg)
        pl.addWidget(Text("Le volume du micro se règle et se teste ensuite dans ⚙ Réglages > Audio.", 12, TEXT_2, wrap=True))

    def _wz_page_search(self, pl):
        pl.addWidget(Text("Recherche web", 22, TEXT, 600))
        pl.addWidget(Text("Pour l'actualité et tout ce qui change, Athena cherche sur le web avec un service en ligne. Le plus simple : Tavily, "
                          "gratuit (1 000 recherches par mois), sans carte bancaire. Crée ton compte, copie ta clé, colle-la ici.", 14, TEXT_2, wrap=True))
        create = self.sv_btn("Créer ma clé Tavily", strong=False, icon="open_in_new"); create.clicked.connect(lambda: open_url(services.key_spec("tavily")["link"]))
        pl.addWidget(row(create, None))
        line = QWidget(); lh = hlay(line, (0, 0, 0, 0), 8)
        self.wz_key = self.sv_field("Colle ta clé Tavily ici (elle commence par tvly-)", secret=True)
        self.wz_key_btn = self.sv_btn("Enregistrer et tester"); self.wz_key_btn.clicked.connect(self.wz_save_key); self.wz_key.returnPressed.connect(self.wz_save_key)
        lh.addWidget(self.wz_key, 1); lh.addWidget(self.wz_key_btn); pl.addWidget(line)
        self.wz_key_msg = Text("", 13, TEXT_2, wrap=True); self.wz_key_msg.hide(); pl.addWidget(self.wz_key_msg)
        pl.addWidget(Text("Sans clé, Athena répond quand même, de mémoire (et le dit). Brave, Jooble, tes boîtes mail et ton agenda "
                          "s'ajoutent dans ⚙ Réglages > Clés et services.", 12, TEXT_2, wrap=True))
        self.wz_key_busy = False

    # --- navigation
    def show_onboarding(self):
        self.wz_step = 0
        self._fill_audio_combos(self.wz_in, self.wz_out)
        self.wz_refresh_place()
        self.wz_show_step()
        self.size_onboarding(); self.wz.show(); self.wz.raise_()
        if getattr(self, "rem_popup", None) is not None and self.rem_popup.isVisible(): self.rem_popup.raise_()

    def size_onboarding(self):
        if not hasattr(self, "wz"): return
        self.wz.setGeometry(self.rect())
        self.wz_box.setFixedSize(min(640, self.width() - 40), min(560, self.height() - 40))

    def wz_show_step(self):
        self.wz_stack.setCurrentIndex(self.wz_step)
        self.wz_dots.setText(f"{self.wz_step + 1} / {self.WZ_STEPS}")
        self.wz_back.setVisible(self.wz_step > 0)
        last = self.wz_step == self.WZ_STEPS - 1
        self.wz_next.label.setText("Commencer" if last else "Suivant")
        self.wz_skip.setVisible(not last)

    def wz_go(self, delta):
        if delta > 0 and self.wz_step == 2: self.wz_save_audio()
        if delta > 0 and self.wz_step == self.WZ_STEPS - 1:
            self.finish_onboarding(); return
        self.wz_step = max(0, min(self.WZ_STEPS - 1, self.wz_step + delta))
        self.wz_show_step()
        if self.wz_step == 1: self.wz_city.setFocus()
        elif self.wz_step == 3: self.wz_key.setFocus()

    def finish_onboarding(self):
        self._save_ui_pref("accueil", True)
        self.wz.hide()
        if hasattr(self, "text_input"): self.text_input.setFocus()

    # --- ville
    def wz_refresh_place(self):
        p = engine.home_place()
        self.wz_place.setText(f"Actuellement : {p['name']}" if p.get("name") else "Aucune ville choisie.")

    def wz_search_city(self):
        q = self.wz_city.text().strip()
        if len(q) < 2: return
        self.wz_city_q = q
        self._clear(self.wz_cities); self.wz_cities.addWidget(Text("Recherche…", 14, TEXT_2))

        def work():
            try: return {"query": q, "results": meteo.search_places(q)}
            except meteo.MeteoError as e: return {"query": q, "error": str(e)}
        self.sv_run(work, self.wz_show_cities)

    def wz_show_cities(self, data):
        if not isinstance(data, dict) or data.get("query") != self.wz_city_q: return
        self._clear(self.wz_cities)
        if data.get("error") or data.get("state") == "erreur":
            self.wz_cities.addWidget(Text("Recherche impossible : vérifie ta connexion, ou passe cette étape.", 13, STATE_COLORS["erreur"], wrap=True)); return
        results = [r for r in (data.get("results") or []) if isinstance(r, dict)][:4]
        if not results:
            self.wz_cities.addWidget(Text(f"Aucune ville trouvée pour « {data['query']} ».", 13, TEXT_2, wrap=True)); return
        for r in results:
            try: lat, lon, name = float(r["lat"]), float(r["lon"]), str(r["name"])
            except (KeyError, TypeError, ValueError): continue
            card = Box(bg=SURFACE, border=BORDER, radius=12); h = hlay(card, (14, 8, 10, 8), 10)
            col = QWidget(); vl = vlay(col, (0, 0, 0, 0), 1); vl.addWidget(Text(name, 14, TEXT, 600))
            if r.get("detail"): vl.addWidget(Text(str(r["detail"]), 12, TEXT_2, wrap=True))
            h.addWidget(col, 1)
            b = self.sv_btn("Choisir", height=32); b.clicked.connect(lambda n=name, la=lat, lo=lon: self.wz_choose_city(n, la, lo)); h.addWidget(b)
            self.wz_cities.addWidget(card)

    def wz_choose_city(self, name, lat, lon):
        try: engine.set_home_place(name, lat, lon)
        except Exception: pass
        self._clear(self.wz_cities); self.wz_city.clear(); self.wz_refresh_place()
        if hasattr(self, "refresh_place_summary"): self.refresh_place_summary()
        self.wz_go(1)

    # --- audio
    def _wz_choice(self, dd):
        d = dd.currentData()
        return "" if d in (None, DEFAULT_AUDIO) else d

    def wz_test_output(self):
        import audio
        name = self._wz_choice(self.wz_out)

        def work():
            sr = 44100
            samples = audio.make_chime(audio.WAKE_CHIME_NOTES, sr)
            try:
                try: audio.play_sound(samples, sr, device=audio.find_device(name, "max_output_channels"))
                except audio.sd.PortAudioError:
                    audio.play_sound(samples, sr, device=None)
                    return services.result("reserve", "Cette sortie ne répond pas : le son est passé par la sortie par défaut de Windows.")
            except Exception as e:
                return services.result("erreur", f"Impossible de jouer un son ({type(e).__name__}).")
            return services.result("ok", "Tu as entendu deux notes ? Alors c'est la bonne sortie.")
        self.sv_run(work, lambda r: self.sv_say(self.wz_audio_msg, r["state"], r["message"]))

    def wz_save_audio(self):
        a_in, a_out = self._wz_choice(self.wz_in), self._wz_choice(self.wz_out)
        self.audio_in, self.audio_out, self.audio_confirmed = a_in, a_out, True
        prefs = engine.load_prefs(); old = prefs.get("audio") if isinstance(prefs.get("audio"), dict) else {}
        engine.save_prefs({**prefs, "audio": {**old, "input": a_in, "output": a_out, "confirmed": True}})
        if hasattr(self, "refresh_audio_summary"): self.refresh_audio_summary()

    # --- recherche web
    def wz_save_key(self):
        if self.wz_key_busy: return
        value = self.wz_key.text()
        if not value.strip():
            self.sv_say(self.wz_key_msg, "erreur", "Colle d'abord ta clé dans le champ."); return
        self.wz_key_busy = True; self.wz_key_btn.label.setText("Essai…"); self.sv_say(self.wz_key_msg, "info", "Essai de la clé auprès de Tavily…")

        def finished(res):
            self.wz_key_busy = False; self.wz_key_btn.label.setText("Enregistrer et tester")
            self.sv_say(self.wz_key_msg, res["state"], res["message"])
            if res["saved"]:
                self.wz_key.clear(); self.sv_after_change()
                if hasattr(self, "sv_keys") and "tavily" in self.sv_keys: self._sv_key_refresh("tavily")
        self.sv_run(lambda: services.save_key("tavily", value), finished)
