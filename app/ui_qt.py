"""Interface d'Athena en PySide6 (Qt) : même dessin, mêmes réglages et mêmes comportements que l'ancienne interface Flet (ui.py), avec en plus
le glisser-déposer natif d'un document. Le moteur (engine.py) est inchangé : il parle à l'interface par les mêmes fonctions de rappel."""
import copy
import ctypes
import datetime
import math
import os
import queue
import re
import sys
import threading
import time
from urllib.parse import unquote, urlparse

from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QConicalGradient, QDesktopServices, QFontMetrics, QLinearGradient, QIcon, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient, QShortcut
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QHBoxLayout, QLineEdit, QMainWindow, QScrollArea, QSizePolicy, QSlider, QStackedWidget,
                               QVBoxLayout, QWidget, QLabel)

import engine
import meteo
import history
import documents
import reminders
import veille
import routines as routines_mod
import audio
import numpy as np
import ui_services
import ui_maj
import maj
from qtkit import *          # palette, icônes, Box, Clickable, Text…  (voir qtkit.py)

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
HELP_PAGE = os.path.join(ASSETS_DIR, "aide.html")          # page d'aide (clés API, mots de passe), ouverte dans le navigateur
HELP_BORDER = "#5900FF41"                                  # liseré du bouton « Aides » : vert « Matrix » (#00FF41) à 35 % d'opacité, très léger
CONTENT_W = 860          # largeur maximale de la colonne de conversation (elle se réduit si la fenêtre est étroite)
SIDEBAR_W = 280          # largeur de la barre latérale des discussions
DEFAULT_KEY = "__defaut__"
ACTIVE_STATUS   = ("Écoute", "Transcription", "Réflexion", "Recherche", "Chargement")
THINKING_STATUS = ("Réflexion", "Recherche", "Lecture", "Routine", "Rédaction")
MIN_SIZE = (920, 560)    # taille minimale de la fenêtre (réduite si l'écran est plus petit)
BRAVE_MIN_WIDTH = 960    # largeur (à droite de la barre latérale) à partir de laquelle un encart de quota (Brave ou Tavily) a la place d'être affiché
QUOTA2_MIN_WIDTH = 980  # ... et à partir de laquelle les deux encarts de quota tiennent côte à côte
NOTE_TEXTS = {"memoire": "Réponse de mémoire, non vérifiée : elle peut contenir des erreurs.",
              "doc": "Rédigé d'après un extrait de Wikipédia (source ci-dessous).",
              "pdf": "Rédigé d'après le document joint : vérifie les chiffres et les dates sur l'original."}


def open_url(url):
    if str(url).lower().startswith(("http://", "https://")): QDesktopServices.openUrl(QUrl(url))


def pill_button(icon, label, strong=False, size=13, pad=(12, 7)):
    """Petit bouton « Ouvrir » (plein, orange) ou « Lire » (contour) des cartes."""
    b = Clickable(bg=ACCENT if strong else None, border=None if strong else BORDER, radius=10)
    hlay(b, (pad[0], pad[1], pad[0], pad[1]), 6)
    b.layout().addWidget(Icon(icon, 16 if size == 13 else 15, ON_ACCENT if strong else ACCENT))
    b.layout().addWidget(Text(label, size, ON_ACCENT if strong else TEXT_2, 600 if strong else 500))
    return b


class FileField(QLineEdit):
    """Champ de saisie : Ctrl+V d'un fichier copié dans l'Explorateur le joint comme un document (le texte se colle normalement)."""
    def __init__(self, on_paste_files):
        super().__init__()
        self._on_paste_files = on_paste_files

    def keyPressEvent(self, e):
        if e.matches(QKeySequence.Paste) and self._on_paste_files():
            e.accept(); return
        super().keyPressEvent(e)


class DropOverlay(QWidget):
    """Calque affiché pendant le glissement d'un fichier au-dessus de la fenêtre."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(18, 19, 21, 215))
        p.setPen(QPen(QColor(ACCENT), 3, Qt.DashLine))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(24, 24, -24, -24), 18, 18)
        p.setPen(QColor(TEXT)); p.setFont(make_font(22, 600))
        p.drawText(self.rect().adjusted(0, -20, 0, -20), Qt.AlignCenter, "Dépose ton document ici")
        p.setPen(QColor(TEXT_2)); p.setFont(make_font(15, 400))
        p.drawText(self.rect().adjusted(0, 50, 0, 50), Qt.AlignCenter, "PDF, Word, Excel, PowerPoint, OpenDocument, texte")


def athena_version():
    """« 0.12.1 bêta » (badge du README, voir maj.installed_version) ; "" si introuvable (on n'affiche alors rien)."""
    return maj.installed_version()


class LoadingOverlay(QWidget):
    """Écran de chargement : voile gris par-dessus l'interface (rendue inaccessible) et icône d'Athena qui pulse au centre,
    l'étape en cours en dessous. Affiché au démarrage (modèle) et au 1er micro (voix), retiré en fondu."""
    PERIOD = 1.4            # secondes par battement
    MIN_SHOWN = 0.5         # reste au moins ce temps (pas de clignotement si le modèle était déjà en mémoire)
    FADE = 0.3              # durée du fondu

    def __init__(self, parent, icon_path):
        super().__init__(parent)
        self.pix = QPixmap(icon_path) if icon_path and os.path.isfile(icon_path) else QPixmap()
        self.kind, self.text, self.top = None, "", ""          # top : petite ligne au-dessus du logo (version d'Athena)
        self.opacity, self._fade_to, self._fade_from, self._fade_t0 = 0.0, 0.0, 0.0, 0.0
        self.shown_at, self._t0 = 0.0, time.monotonic()
        self._hide_timer = QTimer(self); self._hide_timer.setSingleShot(True); self._hide_timer.timeout.connect(self._fade_out)
        self._tick = QTimer(self); self._tick.setInterval(16); self._tick.timeout.connect(self._step)
        self.setFocusPolicy(Qt.StrongFocus)
        self.hide()

    @property
    def active(self): return self.kind is not None

    def start(self, kind, text, fade_in=False, top=""):
        """Montre l'écran (ou change seulement son texte s'il est déjà là)."""
        self._hide_timer.stop()
        self.text, self.top = text, top
        if self.kind is None or self._fade_to == 0.0:
            self.shown_at = time.monotonic()
            if not self.isVisible(): self.opacity = 0.0 if fade_in else 1.0
            self._fade(1.0)
        self.kind = kind
        self.show(); self.raise_(); self.setFocus(); self._tick.start(); self.update()

    def set_text(self, text):
        self.text = text; self.update()

    def finish(self, kind=None):
        """Chargement fini : fondu après le temps minimal. `kind` différent de celui affiché = ignoré."""
        if self.kind is None or (kind is not None and kind != self.kind): return
        self.kind = None
        wait = max(0.0, self.MIN_SHOWN - (time.monotonic() - self.shown_at))
        self._hide_timer.start(int(wait * 1000))

    def _fade_out(self):
        self.fading()
        self._fade(0.0)

    def _fade(self, target):
        self._fade_from, self._fade_to, self._fade_t0 = self.opacity, target, time.monotonic()

    def _step(self):
        k = min(1.0, (time.monotonic() - self._fade_t0) / self.FADE)
        self.opacity = self._fade_from + (self._fade_to - self._fade_from) * k
        if self._fade_to == 0.0 and k >= 1.0:
            self._tick.stop(); self.hide(); self.opacity = 0.0
            if self.kind is None: self.closed()
            return
        self.update()

    def closed(self):
        """Remplacée par la fenêtre : rendre la main à l'interface."""

    def fading(self):
        """Remplacée par la fenêtre : le fondu de sortie commence."""

    # tout ce qui arrive sur l'écran de chargement s'arrête là (rien ne passe à l'interface en dessous)
    def mousePressEvent(self, e): e.accept()
    def mouseReleaseEvent(self, e): e.accept()
    def mouseDoubleClickEvent(self, e): e.accept()
    def wheelEvent(self, e): e.accept()
    def keyPressEvent(self, e): e.accept()
    def focusNextPrevChild(self, _next): return False        # Tab ne sort pas de l'écran de chargement

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        o = self.opacity
        p.fillRect(self.rect(), QColor(18, 19, 21, int(208 * o)))           # voile : l'interface se devine dessous
        beat = (math.sin((time.monotonic() - self._t0) * 2 * math.pi / self.PERIOD) + 1) / 2     # 0 → 1 → 0
        base = max(64, min(120, min(self.width(), self.height()) // 6))
        p.setFont(make_font(15, 500))
        fm = p.fontMetrics()
        lines = self.text.split("\n") if self.text else []                     # « Chargement du modèle… » puis le nom du modèle dessous
        line_h = fm.height()
        text_h = line_h * len(lines)
        text_w = max((fm.horizontalAdvance(l) for l in lines), default=0)
        icon_r, gap = base * 1.04 / 2, 16                                     # rayon de l'icône au plus fort de la pulsation
        below = icon_r + (gap + text_h if self.text else 0)                   # le logo est AU CENTRE du rond, le message sous lui
        top_font = make_font(13, 600)
        top_fm = QFontMetrics(top_font)
        top_h = top_fm.height() if self.top else 0
        top_w = top_fm.horizontalAdvance(self.top) if self.top else 0
        above = icon_r + gap + top_h if self.top else 0                       # la version, au-dessus du logo
        # rayon assez grand pour que la ligne la plus éloignée du centre (corde la plus courte) tienne en entier :
        # corde utile = 2 × √((R − 16)² − distance²) − 36 ≥ largeur du texte (+ 8 px de marge), l'arc reste hors du texte
        radius = max(below + 30, above + 30, 16 + math.hypot(max(text_w, top_w) / 2 + 22, max(below, above)), base * 1.15)
        radius = min(radius, min(self.width(), self.height()) / 2 - 44)
        cx, cy0 = self.width() / 2, self.height() / 2
        cy = cy0                                                               # centre de l'icône = centre du rond
        p.setOpacity(o)
        now = time.monotonic() - self._t0
        accent = QColor(ACCENT)
        disc = QRectF(cx - radius, cy0 - radius, 2 * radius, 2 * radius)
        # 1) halo doux AUTOUR du rond (ombre orangée qui respire), sans toucher au texte
        glow = 34
        g = QRadialGradient(cx, cy0, radius + glow)
        k = radius / (radius + glow)
        for pos, a in ((0.0, 0.0), (k - 0.02, 0.0), (k, 0.16 + 0.12 * beat), (1.0, 0.0)):
            c = QColor(accent); c.setAlphaF(a); g.setColorAt(pos, c)
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(disc.adjusted(-glow, -glow, glow, glow))
        # 2) disque : léger dégradé (plus clair en haut), filet fin
        fill = QLinearGradient(cx, cy0 - radius, cx, cy0 + radius)
        fill.setColorAt(0.0, QColor("#383B41")); fill.setColorAt(1.0, QColor("#24262A"))
        p.setBrush(fill); p.setPen(QPen(QColor(255, 255, 255, 22), 1)); p.drawEllipse(disc.adjusted(0.5, 0.5, -0.5, -0.5))
        # 3) piste fine + arc orange qui tourne (avec une traîne qui s'efface)
        ring = disc.adjusted(11, 11, -11, -11)
        p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(255, 255, 255, 14), 3)); p.drawEllipse(ring)
        angle = (now * 360 / 1.6) % 360                                       # un tour en 1,6 s
        cone = QConicalGradient(cx, cy0, -angle)
        c0 = QColor(accent); c0.setAlphaF(0.0)
        cone.setColorAt(0.0, accent); cone.setColorAt(0.30, c0); cone.setColorAt(1.0, c0)
        pen = QPen(cone, 3); pen.setCapStyle(Qt.RoundCap); p.setPen(pen)
        p.drawArc(ring, int(-angle * 16), int(0.30 * 360 * 16))               # arc de 108° : tête brillante, traîne derrière elle
        # 4) lueur douce derrière l'icône
        size = base * (0.96 + 0.06 * beat)
        halo = size * 0.85
        g = QRadialGradient(cx, cy, halo)
        for pos, a in ((0.0, 0.22 + 0.14 * beat), (0.55, 0.08 + 0.06 * beat), (1.0, 0.0)):
            c = QColor(accent); c.setAlphaF(a); g.setColorAt(pos, c)
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(QRectF(cx - halo, cy - halo, 2 * halo, 2 * halo))
        if not self.pix.isNull():
            p.drawPixmap(QRectF(cx - size / 2, cy - size / 2, size, size), self.pix, QRectF(self.pix.rect()))
        else:                                                                  # icône introuvable : un rond orange
            p.setPen(Qt.NoPen); p.setBrush(accent); p.drawEllipse(QRectF(cx - size / 4, cy - size / 4, size / 2, size / 2))
        if self.top:                                                           # version d'Athena au-dessus du logo
            ty = cy0 - icon_r - gap - top_h
            chord = 2 * math.sqrt(max(0.0, (radius - 16) ** 2 - (cy0 - ty) ** 2)) - 36
            p.setFont(top_font); p.setPen(QColor(TEXT_2))
            r = QRectF(cx - chord / 2, ty, chord, top_h)
            p.drawText(r, Qt.AlignCenter, top_fm.elidedText(self.top, Qt.ElideRight, int(r.width())))
            p.setFont(make_font(15, 500))
        top = cy0 + icon_r + gap                                               # haut du message, sous le logo
        for i, line in enumerate(lines):
            p.setPen(QColor(TEXT_2 if i == 0 else TEXT))                       # 2e ligne (nom du modèle) un peu plus claire
            ty = top + i * line_h
            depth = max(abs(ty - cy0), abs(ty + line_h - cy0))                 # largeur dispo = corde du rond à cette hauteur
            chord = 2 * math.sqrt(max(0.0, (radius - 16) ** 2 - depth * depth)) - 36
            r = QRectF(cx - chord / 2, ty, chord, line_h)
            p.drawText(r, Qt.AlignCenter, fm.elidedText(line, Qt.ElideRight, int(r.width())))


def _go(octets):
    """1 234 567 890 octets → « 1,2 Go »."""
    return f"{octets / 1e9:.1f}".replace(".", ",") + " Go"


class ClickOverlay(QWidget):
    """Voile sombre plein écran (derrière le panneau des réglages ou la fenêtre Audio) ; un clic dessus le ferme."""
    clicked = Signal()
    def __init__(self, parent):
        super().__init__(parent); self.hide()
    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), QColor(18, 19, 21, 153))
    def mousePressEvent(self, e): self.clicked.emit()


def reminder_popup_info(data):
    """Message « reminder » du moteur → (icône, titre, texte du rappel ou "", heure prévue ou "", type, texte de la conversation).
    Le moteur envoie un dictionnaire {text, kind, label, due, late} ; une simple chaîne (ancien format) reste acceptée."""
    if isinstance(data, str): return "alarm_outlined", "Rappel", data[:300], "", "rappel", data[:500]
    if not isinstance(data, dict): return None
    kind = data.get("kind") if data.get("kind") in ("minuteur", "rappel", "reveil") else "rappel"
    label = " ".join(str(data.get("label") or "").split())[:300]
    late = bool(data.get("late"))
    chat = str(data.get("text") or label or "Rappel")[:500]
    if kind == "minuteur":
        icon, title = "timer_outlined", "Minuteur terminé"
        body = label[:1].upper() + label[1:]
    elif kind == "reveil":
        icon, title = "alarm", "Réveil manqué" if late else "Réveil"
        body = "" if engine.normalize_text(label) in ("", "reveil") else label[:1].upper() + label[1:]
    else:
        icon, title = "alarm_outlined", "Rappel manqué" if late else "Rappel"
        body = "" if engine.normalize_text(label) in ("", "rappel") else label[:1].upper() + label[1:]
    when = ""
    try:
        due = datetime.datetime.fromtimestamp(float(data.get("due")))
        day = "" if due.date() == datetime.date.today() else f"le {due.day}/{due.month:02d} "
        when = f"Prévu {day}à {reminders.hour_fr(due)}" + (" : Athena était fermée à ce moment-là." if late else "")
    except (TypeError, ValueError, OverflowError, OSError):
        pass
    return icon, title, body, when, kind, chat


class ReminderPopup(QWidget):
    """Fenêtre d'un rappel qui sonne : voile sombre par-dessus TOUTE la fenêtre (même l'écran de chargement), boîte au centre avec
    un bloc par rappel (icône, titre, texte, heure prévue) et un bouton « Fermer » (ou Échap, ou Entrée). Un clic à côté ne la ferme
    pas : on ne doit pas rater un rappel. Plusieurs rappels à la fois s'empilent dans la même boîte."""
    MAX_SHOWN = 5

    def __init__(self, parent):
        super().__init__(parent); self.hide()
        self.setFocusPolicy(Qt.StrongFocus)
        self.count = 0
        ml = vlay(self); ml.addStretch(1)
        self.box = ModalBox(bg=PANEL, border=ACCENT, radius=16); self.box.setFixedWidth(440)
        bl = vlay(self.box, (24, 22, 24, 22), 16)
        self.list_w = QWidget(); self.list_l = vlay(self.list_w, (0, 0, 0, 0), 14); bl.addWidget(self.list_w)
        self.more = Text("", 13, TEXT_2); self.more.hide(); bl.addWidget(self.more)
        self.close_btn = Clickable(bg=ACCENT, radius=20); self.close_btn.setFixedHeight(40)
        hlay(self.close_btn, (30, 0, 30, 0)).addWidget(Text("Fermer", 15, ON_ACCENT, 600))
        self.close_btn.clicked.connect(self.close_popup)
        bl.addWidget(row(None, self.close_btn, None, spacing=0))
        center = QWidget(); cl = hlay(center); cl.addStretch(1); cl.addWidget(self.box); cl.addStretch(1)
        ml.addWidget(center); ml.addStretch(1)

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), QColor(18, 19, 21, 170))

    def mousePressEvent(self, e): e.accept()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space): self.close_popup()
        else: super().keyPressEvent(e)

    def add(self, icon, title, body, when):
        """Ajoute un rappel (le plus récent en haut) ; au-delà de MAX_SHOWN, une ligne « et N autres »."""
        self.count += 1
        if self.count > self.MAX_SHOWN:
            n = self.count - self.MAX_SHOWN
            self.more.setText(f"… et {n} autre{'s' if n > 1 else ''} rappel{'s' if n > 1 else ''} (voir la conversation)."); self.more.show()
            return
        w = QWidget(); c = vlay(w, (0, 0, 0, 0), 4)                  # tout centré : icône au-dessus, puis titre, texte, heure
        c.addWidget(Icon(icon, 32, ACCENT), 0, Qt.AlignHCenter); c.addSpacing(4)
        c.addWidget(Text(title, 18, TEXT, 600, wrap=True, align=Qt.AlignHCenter))
        if body: c.addWidget(Text(body, 15, TEXT, sel=True, wrap=True, align=Qt.AlignHCenter))
        if when: c.addWidget(Text(when, 13, TEXT_2, wrap=True, align=Qt.AlignHCenter))
        if self.list_l.count():
            sep = Box(bg=BORDER); sep.setFixedHeight(1); self.list_l.insertWidget(0, sep)
        self.list_l.insertWidget(0, w)

    def show_over(self, geometry):
        self.setGeometry(geometry); self.show(); self.raise_(); self.setFocus()

    def close_popup(self):
        self.hide(); self.count = 0; self.more.hide()
        while self.list_l.count():
            it = self.list_l.takeAt(0); w = it.widget()
            if w is not None: w.setParent(None); w.deleteLater()


class LevelMeter(QWidget):
    """Barre de niveau du micro (de -60 à 0 dB) : grise = trop faible, verte = bon niveau, rouge = trop fort (le son sature)."""
    LOW, HIGH, FLOOR = -34.0, -6.0, -60.0
    GOOD, BAD = VEILLE_FIT_COLORS["ok"], VEILLE_FIT_COLORS["no"]

    def __init__(self):
        super().__init__(); self.setFixedHeight(16)
        self.level, self.peak, self.clip = self.FLOOR, self.FLOOR, False

    def set_level(self, level, peak, clip):
        self.level, self.peak, self.clip = level, peak, clip; self.update()

    def zone(self, db, clip=False):
        return "haut" if clip or db >= self.HIGH else "bon" if db >= self.LOW else "bas"

    def _x(self, db):
        return (min(0.0, max(self.FLOOR, db)) - self.FLOOR) / -self.FLOOR * self.width()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()); path = QPainterPath(); path.addRoundedRect(r, r.height() / 2, r.height() / 2); p.setClipPath(path)
        p.fillRect(r, QColor(SURFACE_2))
        for a, b_, col in ((self.LOW, self.HIGH, self.GOOD), (self.HIGH, 0.0, self.BAD)):          # zones repères, très pâles
            c = QColor(col); c.setAlpha(45); p.fillRect(QRectF(self._x(a), 0, self._x(b_) - self._x(a), r.height()), c)
        z = self.zone(self.level, self.clip)
        p.fillRect(QRectF(0, 0, self._x(self.level), r.height()), QColor({"haut": self.BAD, "bon": self.GOOD, "bas": DOT_OFF}[z]))
        if self.peak > self.FLOOR + 1:
            p.setPen(QPen(QColor(255, 255, 255, 190), 2)); x = self._x(self.peak); p.drawLine(int(x), 2, int(x), int(r.height()) - 2)


class ClearOverlay(ClickOverlay):
    """Calque invisible plein écran (derrière le menu des rappels) : un clic n'importe où ailleurs ferme le menu."""
    def paintEvent(self, _): pass


class FlowInner(QWidget):
    """Contenu d'une zone défilante : sa hauteur vient de la largeur disponible (textes qui passent à la ligne), jamais d'un minimum calculé trop grand."""
    def minimumSizeHint(self): return QSize(0, 0)


class ListInner(QWidget):
    """Contenu d'une liste qui défile (discussions de la barre de gauche) : il ne se tasse JAMAIS sous la hauteur de ses lignes
    (constat du 23/12/2026 : avec FlowInner, minimum 0, les lignes s'écrasaient les unes sur les autres au lieu de faire défiler)."""
    def minimumSizeHint(self):
        lay = self.layout()
        return QSize(0, lay.sizeHint().height() if lay else 0)


def _mouse_down():
    """Bouton gauche enfoncé ? (demandé à Windows : pendant le déplacement d'une fenêtre, Qt ne le sait pas)"""
    try: return bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)
    except Exception: return False


class AthenaWindow(ui_services.ServicesMixin, ui_services.OnboardingMixin, ui_maj.AboutMixin, QMainWindow):
    quit_ready = Signal()

    def __init__(self, store=None):
        super().__init__()
        self.setWindowTitle("Athena")
        self.resize(1408, 792)                   # taille provisoire : voir place_on_screen (pourcentage de l'écran)
        self.setMinimumSize(*MIN_SIZE)
        self._auto_size = None                   # dernière taille choisie par Athena (différente de la taille actuelle = tu l'as redimensionnée)
        for nom in ("athena-qt.png", "athena.ico"):                # icône ronde de la nouvelle interface, sinon l'ancienne
            ico = os.path.join(ASSETS_DIR, nom)
            if os.path.isfile(ico): self.setWindowIcon(QIcon(ico)); break
        self.setAcceptDrops(True)
        self.setStyleSheet(f"QMainWindow, QWidget#root {{ background: {BG}; }}")

        # ----- état (les mêmes variables que l'ancienne interface)
        self.assistant = None
        self.mic_on = False
        self.pending_sources, self.pending_actions, self.pending_agenda, self.pending_mails, self.pending_veille, self.pending_note, self.pending_weather = [], [], None, None, None, None, None
        prefs = engine.load_prefs()
        audio_pref = prefs.get("audio") if isinstance(prefs.get("audio"), dict) else {}
        self.audio_in, self.audio_out = str(audio_pref.get("input") or ""), str(audio_pref.get("output") or "")
        self.audio_confirmed = bool(audio_pref.get("confirmed"))
        self.audio_done = None
        self.current_turn = None
        self.pending = None
        self.pending_label = None
        self.ui_queue = queue.Queue()
        self.store = store or history.HistoryStore()
        if not engine.HISTORY_KEEP_PRIVATE:
            n = self.store.scrub_private()
            if n: print(f"[Historique] garder_prive désactivé : {n} échange(s) privé(s) effacé(s) de l'historique.")
        self.conv_id = None
        self.closing = False
        self._closed_ok = False
        self.routine_active = False
        self.last_question = None
        self.turn_private = False
        ui_prefs = prefs.get("ui", {}) if isinstance(prefs.get("ui"), dict) else {}
        self.sidebar_open = bool(ui_prefs.get("sidebar", True))
        self.show_tokens = bool(ui_prefs.get("tokens", True))
        self.show_brave = bool(ui_prefs.get("brave", True))
        self.show_tavily = bool(ui_prefs.get("tavily", self.show_brave))   # réglage séparé ; avant, « brave » valait pour les deux
        self.brave_state = {"info": None, "tavily": None, "avail": 99999}
        self.doc_state = {"name": None}

        self._build()
        self.load_overlay = LoadingOverlay(self, os.path.join(ASSETS_DIR, "athena-qt.png"))
        self.load_overlay.closed = self._loading_closed
        self.load_overlay.fading = lambda: self._welcome_visible(True)      # l'accueil réapparaît sous le voile qui s'efface
        self._build_onboarding()                             # accueil du premier lancement (au-dessus du chargement : on règle pendant qu'il charge)
        self.rem_popup = ReminderPopup(self)                 # fenêtre d'un rappel qui sonne : au-dessus de tout, même du chargement
        self.quit_ready.connect(self._finish_close)
        self.callbacks = {
            "on_status": lambda t: self.ui_queue.put(("status", t)), "on_user_text": lambda t: self.ui_queue.put(("user_text", t)),
            "on_ai_text": lambda t: self.ui_queue.put(("ai_text", t)), "on_sources": lambda s: self.ui_queue.put(("sources", s)),
            "on_stop": lambda: self.ui_queue.put(("stop", "")), "on_mode": lambda m: self.ui_queue.put(("mode", m)),
            "on_private": lambda: self.ui_queue.put(("private", "")), "on_note": lambda k: self.ui_queue.put(("note", k)),
            "on_reminder": lambda t: self.ui_queue.put(("reminder", t)), "on_reminders": lambda l: self.ui_queue.put(("reminders", l)), "on_usage": lambda i: self.ui_queue.put(("usage", i)), "on_tavily": lambda i: self.ui_queue.put(("tavily", i)),
            "on_document": lambda i: self.ui_queue.put(("document", i)), "on_routine": lambda a: self.ui_queue.put(("routine", bool(a))),
            "on_action": lambda n: self.ui_queue.put(("action", n)), "on_agenda": lambda d: self.ui_queue.put(("agenda", d)),
            "on_weather": lambda d: self.ui_queue.put(("weather", d)),
            "on_mails": lambda d: self.ui_queue.put(("mails", d)), "on_veille": lambda d: self.ui_queue.put(("veille", d)),
            "on_quit": lambda: self.ui_queue.put(("quit", "")), "on_tokens": lambda i: self.ui_queue.put(("tokens", i)),
            "on_loaded": lambda k: self.ui_queue.put(("loaded", k)),
            "on_log": lambda m: print(m)}
        self._poll = QTimer(self); self._poll.timeout.connect(self.process_ui_queue); self._poll.start(100)

        self.refresh_mic(); self.refresh_send(); self.refresh_hint(); self.refresh_welcome(); self.set_run_button("off")
        self.refresh_audio_summary(); self.refresh_sidebar(); self.apply_layout()

    def begin(self):
        """Démarre Athena toute seule (plus de bouton « Démarrer ») et les vérifications discrètes."""
        self.start_ia()
        threading.Thread(target=engine.prepare_mail_icons, daemon=True).start()
        QTimer.singleShot(300, self.maybe_show_onboarding)          # premier lancement : accueil en 4 écrans (une seule fois)
        self.init_updates()                                          # mise à jour : état connu, puis vérification (une fois par jour)

    # ================================================================== taille de la fenêtre
    def place_on_screen(self, screen, center=True):
        """Donne à la fenêtre `[affichage] taille_fenetre` % de la largeur et de la hauteur de cet écran, sans dépasser la place libre (barre des
        tâches, bordures), et la centre. Qt compte déjà la mise à l'échelle de Windows (125 %, 150 %…)."""
        if screen is None: return
        full, free = screen.geometry(), screen.availableGeometry()
        extra_w, extra_h = self.frameGeometry().width() - self.width(), self.frameGeometry().height() - self.height()      # bordures et barre de titre
        max_w, max_h = free.width() - extra_w, free.height() - extra_h
        self.setMinimumSize(min(MIN_SIZE[0], max_w), min(MIN_SIZE[1], max_h))
        ratio = engine.WINDOW_PERCENT / 100
        self.resize(min(max_w, max(self.minimumWidth(), round(full.width() * ratio))), min(max_h, max(self.minimumHeight(), round(full.height() * ratio))))
        self._auto_size = self.size()
        if center:
            self.move(free.x() + (free.width() - self.width() - extra_w) // 2, free.y() + (free.height() - self.height() - extra_h) // 2)

    def follow_screen(self):
        """Fenêtre déplacée sur un autre écran : sa taille est recalculée pour lui, une fois la souris relâchée."""
        handle = self.windowHandle()
        if handle is None: return
        self._screen_timer = QTimer(self); self._screen_timer.setInterval(200)
        self._screen_timer.timeout.connect(self._fit_new_screen)
        handle.screenChanged.connect(lambda _s: self._screen_timer.start())

    def _fit_new_screen(self):
        if _mouse_down(): return                 # déplacement en cours : on réessaie dans 0,2 s
        self._screen_timer.stop()
        if self.isMaximized() or self.isFullScreen() or self.isMinimized(): return
        d = self.size() - self._auto_size
        if max(abs(d.width()), abs(d.height())) > 3: return      # taille choisie à la main : respectée (3 px : arrondis entre écrans d'échelle différente)
        self.place_on_screen(self.screen())

    # ================================================================== construction
    def _build(self):
        root = QWidget(); root.setObjectName("root"); self.setCentralWidget(root)
        self.root = root
        root.installEventFilter(self)            # on suit la taille réelle de la zone centrale (calques, marges de la conversation)
        outer = hlay(root)

        # ---------- barre latérale
        self.sidebar = Box(bg=PANEL); self.sidebar.setFixedWidth(SIDEBAR_W)
        sl = vlay(self.sidebar, (14, 16, 10, 14), 12)
        # nom d'Athena + bouton ☰ en haut de la barre (sur la ligne de l'en-tête) ; barre masquée : ils passent dans l'en-tête
        self.side_brand = QWidget(); sbl = hlay(self.side_brand, (8, 0, 0, 0), 10)
        sbl.addWidget(Dot(12, ACCENT)); sbl.addWidget(Text("Athena", 18, TEXT, 600)); sbl.addStretch(1)
        self.side_menu_btn = IconButton("menu", 22, TEXT_2, 40, "Masquer les discussions"); self.side_menu_btn.clicked.connect(self.toggle_sidebar)
        sbl.addWidget(self.side_menu_btn)
        sl.addWidget(self.side_brand)
        # compteur de tokens, tout en haut, séparé des discussions par un fin filet orange
        self.tokens_area = QWidget(); tal = vlay(self.tokens_area, (0, 0, 0, 2), 14)
        self.tokens_box, self.tok_dot, self.tok_count, self.tok_detail = self._stat_box("Discussion", 0, "Tokens générés par l'IA dans la discussion ouverte (masquable dans ⚙)")
        self.tok_count.setText("0 tokens"); self.tok_detail.setText("Aucune réponse pour l'instant")
        # total de tout ce que l'IA a généré, gardé d'un lancement à l'autre (prefs.json, clé « stats »)
        # (la ligne du dessus = dernière génération)
        self.tok_total, self.tok_since = self._load_token_total()
        self.tok_pending, self.tok_saved = 0, self.tok_total
        self.conv_tok_pending = 0          # tokens d'une discussion pas encore enregistrée (1re réponse en cours)
        self.tok_total_label = Text("", 12, TEXT_2); self.tokens_box.layout().addWidget(self.tok_total_label)
        self._show_token_total()
        self.tokens_line = Box(bg="#73" + ACCENT.lstrip("#")); self.tokens_line.setFixedHeight(1)      # orange à 45 % : discret
        tal.addWidget(self.tokens_box); tal.addWidget(self.tokens_line)
        self.tokens_area.setVisible(self.show_tokens); sl.addWidget(self.tokens_area)
        sl.addWidget(Text("DISCUSSIONS", 13, TEXT_2, 600))
        self.new_chat_btn = Clickable(border=BORDER, radius=12); self.new_chat_btn.setToolTip("Commencer une nouvelle discussion")
        hlay(self.new_chat_btn, (14, 10, 14, 10), 8)
        self.new_chat_btn.layout().addWidget(Icon("add", 18, ACCENT)); self.new_chat_btn.layout().addWidget(Text("Nouvelle discussion", 14, TEXT, 500))
        self.new_chat_btn.layout().addStretch(1)
        self.new_chat_btn.clicked.connect(self.new_conversation)
        sl.addWidget(self.new_chat_btn)
        self.side_scroll = self._scroll_area()
        self.side_inner = ListInner(); self.side_lay = vlay(self.side_inner, (0, 0, 0, 0), 4); self.side_lay.addStretch(1)
        self.side_scroll.setWidget(self.side_inner)
        sl.addWidget(self.side_scroll, 1)
        sl.addWidget(Text(f"Les discussions non épinglées sont supprimées après {history.RETENTION_DAYS} jours sans activité. Épingle-les pour les garder.",
                          12, TEXT_2, wrap=True))
        self.side_line = Box(bg=LINE); self.side_line.setFixedWidth(1)
        self.sidebar.setVisible(self.sidebar_open); self.side_line.setVisible(self.sidebar_open)
        outer.addWidget(self.sidebar); outer.addWidget(self.side_line)

        right = QWidget(); rl = vlay(right)
        outer.addWidget(right, 1)

        # ---------- en-tête
        header = QWidget(); hl = hlay(header, (24, 12, 24, 12), 12); self.header = header
        # ☰ + « Athena » dans l'en-tête seulement quand la barre des discussions est masquée (sinon ils sont en haut de la barre)
        self.head_brand = QWidget(); hbl = hlay(self.head_brand, (0, 0, 6, 0), 10)
        self.sidebar_btn = IconButton("menu", 22, TEXT_2, 40, "Afficher les discussions"); self.sidebar_btn.clicked.connect(self.toggle_sidebar)
        hbl.addWidget(self.sidebar_btn); hbl.addWidget(Dot(12, ACCENT)); hbl.addWidget(Text("Athena", 18, TEXT, 600))
        self.head_brand.setVisible(not self.sidebar_open)
        hl.addWidget(self.head_brand)
        brand = QWidget(); bl = hlay(brand, (0, 0, 0, 0), 10)          # encarts Brave et Tavily, à gauche de l'en-tête
        self.brave_box, self.brave_dot, self.brave_count, self.brave_detail = self._stat_box("Brave", 14, "")
        self.tavily_box, self.tavily_dot, self.tavily_count, self.tavily_detail = self._stat_box("Tavily", 8, "")
        self.brave_box.setVisible(False); self.tavily_box.setVisible(False)
        bl.addWidget(self.brave_box); bl.addWidget(self.tavily_box); bl.addStretch(1)
        hl.addWidget(brand, 1)
        self.build_update_pill(hl)              # pastille « Mise à jour » (cachée tant qu'aucune nouvelle version n'est connue)
        # pastille « Routines » (menu déroulant : lancer, modifier, créer)
        self.rtm_items = []
        self.rtm_pill = Clickable(bg=SURFACE, radius=18); self.rtm_pill.setFixedHeight(36)
        self.rtm_pill.setToolTip("Tes routines : clique pour en lancer une, la modifier ou en créer une")
        ml_ = hlay(self.rtm_pill, (12, 0, 12, 0), 8)
        self.rtm_label = Text("Routines", 14, TEXT); ml_.addWidget(Icon("event_repeat", 18, ACCENT)); ml_.addWidget(self.rtm_label)
        self.rtm_count = Box(bg=ACCENT, radius=9); self.rtm_count.setFixedHeight(18)
        self.rtm_count_text = Text("0", 11, ON_ACCENT, 700, align=Qt.AlignCenter)
        hlay(self.rtm_count, (6, 0, 6, 0)).addWidget(self.rtm_count_text)
        self.rtm_count.setVisible(False); ml_.addWidget(self.rtm_count); ml_.addWidget(Icon("expand_more", 18, TEXT_2))
        self.rtm_pill.clicked.connect(self.toggle_routines_menu)
        self._fit_width(self.rtm_pill, 14)
        hl.addWidget(self.rtm_pill)
        # pastille « Rappels » (menu déroulant : liste, modification, suppression)
        self.rem_items, self.rem_editing = [], None
        self.rem_pill = Clickable(bg=SURFACE, radius=18); self.rem_pill.setFixedHeight(36)
        self.rem_pill.setToolTip("Rappels, minuteurs et réveils en cours : clique pour les voir, les modifier ou les supprimer")
        rl_ = hlay(self.rem_pill, (12, 0, 12, 0), 8)
        self.rem_label = Text("Rappels", 14, TEXT); rl_.addWidget(Icon("alarm_outlined", 18, ACCENT)); rl_.addWidget(self.rem_label)
        self.rem_count = Box(bg=ACCENT, radius=9); self.rem_count.setFixedHeight(18)
        self.rem_count_text = Text("0", 11, ON_ACCENT, 700, align=Qt.AlignCenter)
        hlay(self.rem_count, (6, 0, 6, 0)).addWidget(self.rem_count_text)
        self.rem_count.setVisible(False); rl_.addWidget(self.rem_count); rl_.addWidget(Icon("expand_more", 18, TEXT_2))
        self.rem_pill.setVisible(bool(engine.REMINDERS_ACTIVE)); self.rem_pill.clicked.connect(self.toggle_reminders)
        self._fit_width(self.rem_pill, 14)          # ne jamais rogner « Rappels » (c'est la pastille d'état qui cède)
        hl.addWidget(self.rem_pill)
        # pastille d'état
        self.status_pill = Box(bg=SURFACE, radius=18); self.status_pill.setFixedHeight(36)
        sp = hlay(self.status_pill, (14, 0, 14, 0), 8)
        self.status_dot = Dot(8, DOT_OFF); self.status_label = ElideLabel("Hors ligne", 14, TEXT_2)
        self.status_label.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred); self.status_label.setMinimumWidth(50)   # se raccourcit (« … ») si la place manque
        sp.addWidget(self.status_dot); sp.addWidget(self.status_label)
        hl.addWidget(self.status_pill)
        self.settings_btn = IconButton("settings", 22, TEXT_2, 40, "Réglages"); self.settings_btn.clicked.connect(lambda: self.open_settings())
        hl.addWidget(self.settings_btn)
        self.run_btn = Clickable(bg=ACCENT, radius=22); self.run_btn.setFixedHeight(44)
        rb = hlay(self.run_btn, (20, 0, 20, 0), 8)
        rb.addWidget(Icon("refresh", 18, ON_ACCENT)); rb.addWidget(Text("Relancer", 15, ON_ACCENT, 600))
        self.run_btn.clicked.connect(self.on_run_click)
        hl.addWidget(self.run_btn)
        rl.addWidget(header)
        line = Box(bg=LINE); line.setFixedHeight(1); rl.addWidget(line)

        # ---------- corps : accueil ou conversation
        self.stack = QStackedWidget()
        welcome = QWidget(); wl = vlay(welcome, (0, 0, 0, 0), 12); wl.addStretch(1)
        self.welcome_title = Text("Athena", 44, TEXT, 600, align=Qt.AlignCenter); wl.addWidget(self.welcome_title)
        self.welcome_sub = Text("", 17, TEXT_2, align=Qt.AlignCenter); wl.addWidget(self.welcome_sub)
        wl.addStretch(1)
        self.stack.addWidget(welcome)
        self.chat_scroll = self._scroll_area()
        self.chat_inner = FlowInner(); self.chat_lay = vlay(self.chat_inner, (24, 36, 24, 24), 32); self.chat_lay.addStretch(1)
        self.chat_scroll.setWidget(self.chat_inner)
        self.stack.addWidget(self.chat_scroll)
        rl.addWidget(self.stack, 1)

        # ---------- pied : Stop, pastille du document, saisie, ligne d'aide
        footer = QWidget(); fl = vlay(footer, (24, 8, 24, 18), 8)
        self.stop_btn = Clickable(bg=SURFACE, border=ACCENT, radius=20)
        self.stop_btn.setToolTip("Couper la voix et arrêter la routine (ou tape « stop », ou dis « stop » entre deux parties)")
        hlay(self.stop_btn, (18, 8, 18, 8), 8)
        self.stop_btn.layout().addWidget(Icon("stop_circle_outlined", 20, ACCENT)); self.stop_btn.layout().addWidget(Text("Stop", 14, TEXT, 600))
        self.stop_btn.setVisible(False); self.stop_btn.clicked.connect(self.stop_routine)
        fl.addWidget(self.stop_btn, 0, Qt.AlignHCenter)
        self.pdf_chip = Box(bg=SURFACE, border=ACCENT, radius=16); self.pdf_chip.setFixedWidth(CONTENT_W); self.pdf_chip.setVisible(False)
        pc = hlay(self.pdf_chip, (14, 2, 4, 2), 8)
        pc.addWidget(Icon("description_outlined", 18, ACCENT))
        self.pdf_name = ElideLabel("", 13, TEXT); pc.addWidget(self.pdf_name, 1)
        self.pdf_detail = Text("", 12, TEXT_2); pc.addWidget(self.pdf_detail)
        self.pdf_close = IconButton("close", 16, TEXT_2, 32, "Fermer le document"); self.pdf_close.clicked.connect(self.close_pdf)
        pc.addWidget(self.pdf_close)
        fl.addWidget(self.pdf_chip, 0, Qt.AlignHCenter)
        self.input_bar = Box(bg=SURFACE, border=BORDER, radius=32); self.input_bar.setFixedWidth(CONTENT_W)
        ib = hlay(self.input_bar, (8, 8, 8, 8), 8)
        self.attach_btn = CircleButton("attach_file", SURFACE_2, 22, ICON_GREY,
            "Joindre un document (PDF, Word, Excel, PowerPoint, texte) : Athena le lit et répond à tes questions dessus (il reste sur ton PC). "
            "Autres moyens : glisse-le dans la fenêtre, copie un fichier dans l'Explorateur puis Ctrl+V ici, ou colle son chemin.")
        self.attach_btn.clicked.connect(self.attach_click)
        self.mic_btn = CircleButton("mic_off", SURFACE_2, 22, ICON_GREY); self.mic_btn.clicked.connect(self.toggle_mic)
        self.text_input = FileField(self.paste_files)
        self.text_input.setFrame(False)
        self.text_input.setStyleSheet(f"QLineEdit {{ background: transparent; border: none; color: {TEXT}; padding: 12px 4px; "
                                      f"selection-background-color: {ACCENT}; selection-color: {ON_ACCENT}; }}")
        self.text_input.setFont(make_font(16))
        pal = self.text_input.palette(); pal.setColor(pal.ColorRole.PlaceholderText, QColor(TEXT_2)); self.text_input.setPalette(pal)
        self.text_input.setPlaceholderText("Écris ta question…")
        self.text_input.returnPressed.connect(self.send_typed_message); self.text_input.textChanged.connect(lambda _: self.refresh_send())
        self.send_btn = CircleButton("arrow_upward", SURFACE_2, 22, TEXT_2, "Envoyer"); self.send_btn.clicked.connect(self.send_typed_message)
        for w, st in ((self.attach_btn, 0), (self.mic_btn, 0), (self.text_input, 1), (self.send_btn, 0)): ib.addWidget(w, st)
        fl.addWidget(self.input_bar, 0, Qt.AlignHCenter)
        self.hint = Text("", 13, TEXT_2, align=Qt.AlignCenter); fl.addWidget(self.hint)
        rl.addWidget(footer)

        # ---------- bouton « Aides », en bas à droite (placé par apply_layout ; créé avant les calques : ils passent par-dessus)
        self.help_btn = Clickable(bg=SURFACE, border=HELP_BORDER, radius=16); self.help_btn.setParent(root)
        self.help_btn.setToolTip("Aides : créer et ajouter tes clés API et tes mots de passe (page qui s'ouvre dans ton navigateur)")
        hlay(self.help_btn, (10, 6, 12, 6), 6)
        self.help_btn.layout().addWidget(Icon("help_outline", 18, ACCENT))
        self.help_label = Text("Aides", 13, TEXT_2, 500); self.help_btn.layout().addWidget(self.help_label)
        self.help_btn.clicked.connect(self.open_help)

        # ---------- calques : glisser-déposer, réglages, fenêtre Audio
        self.drop_overlay = DropOverlay(root)
        self._build_settings(root)
        self._build_audio_modal(root)
        self._build_routines_modal(root)
        self._build_reminders(root)
        self._build_routines_menu(root)
        QShortcut(QKeySequence.Paste, self, activated=self.paste_files)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.on_escape)

    def _scroll_area(self):
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QScrollArea.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setStyleSheet(f"""QScrollArea {{ background: transparent; border: none; }}
            QScrollArea > QWidget > QWidget {{ background: transparent; }}
            QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
            QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 4px; min-height: 40px; margin: 2px; }}
            QScrollBar::handle:vertical:hover {{ background: #5A5F67; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}""")
        return sc

    @staticmethod
    def _fit_width(box, extra=0):
        """Largeur minimale = celle du contenu ACTUEL (Qt garde sinon en mémoire la taille du texte précédent) : un encart n'est jamais rogné."""
        for child in [*box.findChildren(QWidget), box]:
            child.updateGeometry()
            if child.layout(): child.layout().invalidate()
        box.setMinimumWidth(box.sizeHint().width() + extra)

    def _stat_box(self, title, left_margin, tip):
        """Encart de l'en-tête (« Génération », « Brave ») : point, titre, valeur en gras, ligne de détail."""
        box = Box(bg=SURFACE, border=BORDER, radius=12)
        box.setToolTip(tip)
        lay = vlay(box, (12, 6, 12, 6), 2)
        top = QWidget(); tl = hlay(top, (0, 0, 0, 0), 8)
        dot = Dot(8, TEXT_2); count = Text("", 12, TEXT, 600)
        tl.addWidget(dot); tl.addWidget(Text(title, 12, TEXT_2)); tl.addWidget(count); tl.addStretch(1)
        detail = Text("", 12, TEXT_2)
        lay.addWidget(top); lay.addWidget(detail)
        return box, dot, count, detail

    # ---------- fenêtre « Réglages » (⚙) : onglets à gauche, contenu de l'onglet à droite
    ST_TABS = (("audio", "headset_mic", "Audio"), ("lieu", "place_outlined", "Lieu"), ("modele", "memory", "Modèle"),
               ("services", "vpn_key", "Clés et services"), ("routines", "event_repeat", "Routines"), ("affichage", "desktop_windows", "Affichage"),
               ("apropos", "info_outline", "À propos"))
    ST_TITLES = {"audio": "Audio", "lieu": "Ma ville", "modele": "Modèle de langage", "services": "Clés et services", "routines": "Mes routines",
                 "affichage": "Affichage", "apropos": "À propos d'Athena"}

    def _build_settings(self, root):
        self.st_tab, self.st_buttons, self.st_pages = "audio", {}, {}
        self.md_info, self.pull, self.pull_error, self.md_prog = None, None, {}, {}
        self.pc_query = ""
        self.st_modal = ClickOverlay(root); self.st_modal.clicked.connect(self.close_settings)     # un clic à côté de la fenêtre la ferme
        ml = vlay(self.st_modal); ml.addStretch(1)
        self.st_box = ModalBox(bg=PANEL, border=BORDER, radius=16)
        bl = hlay(self.st_box, (1, 1, 1, 1), 0)
        side = Box(border=BORDER, sides="r"); side.setFixedWidth(230)
        sl = vlay(side, (14, 20, 14, 18), 4)
        sl.addWidget(row(10, Text("Réglages", 20, TEXT, 600))); sl.addSpacing(14)
        for key, icon, label in self.ST_TABS:
            b = Clickable(radius=12); b.setFixedHeight(46); b.setObjectName(f"tab_{key}")
            h = hlay(b, (8, 0, 12, 0), 12)
            bar = Box(radius=2); bar.setFixedSize(4, 22)                    # petit trait orange devant l'onglet ouvert
            ic, tx = Icon(icon, 22, TEXT_2), Text(label, 15, TEXT_2, 600)
            h.addWidget(bar); h.addWidget(ic); h.addWidget(tx); h.addStretch(1)
            b.clicked.connect(lambda k=key: self.show_tab(k))
            self.st_buttons[key] = (b, bar, ic, tx); sl.addWidget(b)
        sl.addStretch(1)
        sl.addWidget(Text("La voix, la pause de fin de phrase et les mots-clés de recherche se règlent dans config.toml.", 12, TEXT_2, wrap=True))
        bl.addWidget(side)
        right = QWidget(); rl = vlay(right, (0, 0, 0, 0), 0)
        head = QWidget(); hh = hlay(head, (28, 18, 14, 6), 8)
        self.st_title = Text("", 20, TEXT, 600); hh.addWidget(self.st_title); hh.addStretch(1)
        close = IconButton("close", 22, TEXT_2, 40, "Fermer (Échap)"); close.clicked.connect(self.close_settings); hh.addWidget(close)
        rl.addWidget(head)
        self.st_stack = QStackedWidget(); rl.addWidget(self.st_stack, 1)
        for key, build in (("audio", self._page_audio), ("lieu", self._page_places), ("modele", self._page_models), ("services", self._page_services),
                           ("routines", self._page_routines), ("affichage", self._page_display), ("apropos", self._page_about)):
            scroll = self._scroll_area(); inner = FlowInner(); lay = vlay(inner, (28, 8, 24, 24), 14)
            build(lay); lay.addStretch(1)
            scroll.setWidget(inner); self.st_stack.addWidget(scroll); self.st_pages[key] = scroll
        bl.addWidget(right, 1)
        center = QWidget(); cl = hlay(center); cl.addStretch(1); cl.addWidget(self.st_box); cl.addStretch(1)
        ml.addWidget(center); ml.addStretch(1)
        self.refresh_place_summary(); self.refresh_model_summary(); self.refresh_routines_summary()
        self.show_tab(self.st_tab, load=False)

    @staticmethod
    def _label(text):
        return Text(text, 12, TEXT_2, 600)

    def _page_audio(self, lay):
        lay.addWidget(Text("Le micro et la sortie qu'Athena utilise quand tu lui parles. Le changement s'applique tout de suite, même micro allumé.", 14, TEXT_2, wrap=True))
        self.mt_mode, self.mt_stream, self.mt_blocks, self.mt_rec, self.mt_resume = None, None, [], [], False
        self.mt_gain, self.mt_hist, self.mt_level, self._default_in = 4.0, [], LevelMeter.FLOOR, ""
        self.st_in, self.st_out = NoWheelCombo(), NoWheelCombo()
        for label, dd in (("Micro", self.st_in), ("Sortie audio", self.st_out)):
            dd.setStyleSheet(self._combo_css()); dd.setFont(make_font(14)); dd.setFocusPolicy(Qt.StrongFocus)
            lay.addWidget(self._label(label)); lay.addWidget(dd)
            if dd is self.st_out:
                self.out_test_btn = self._small_btn("volume_up", "Tester la sortie"); self.out_test_btn.clicked.connect(self.test_output)
                lay.addWidget(row(self.out_test_btn, None))
        self.st_in.currentIndexChanged.connect(self.on_settings_mic_changed)
        lay.addSpacing(4)
        lay.addWidget(self._label("Volume du micro"))
        card = Box(bg=SURFACE, border=BORDER, radius=14); cl = vlay(card, (16, 14, 16, 14), 10)
        top = QWidget(); tl = hlay(top, (0, 0, 0, 0), 12)
        self.gain_slider = NoWheelSlider(Qt.Horizontal); self.gain_slider.setRange(2, 40); self.gain_slider.setPageStep(2)
        self.gain_slider.setFocusPolicy(Qt.StrongFocus)
        self.gain_slider.setStyleSheet(
            f"QSlider::groove:horizontal {{ height: 6px; background: {SURFACE_2}; border-radius: 3px; }}"
            f"QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 3px; }}"
            f"QSlider::handle:horizontal {{ background: {TEXT}; width: 18px; height: 18px; margin: -6px 0; border-radius: 9px; }}")
        self.gain_slider.valueChanged.connect(self.on_gain_changed)
        self.gain_value = Text("x4", 15, TEXT, 600); self.gain_value.setFixedWidth(46)
        self.gain_reset = Clickable(radius=14); self.gain_reset.setFixedHeight(28); self.gain_reset.setToolTip("Revenir au volume de config.toml")
        hlay(self.gain_reset, (10, 0, 10, 0)).addWidget(Text("Par défaut", 12, TEXT_2, 500)); self.gain_reset.clicked.connect(self.reset_gain)
        tl.addWidget(self.gain_slider, 1); tl.addWidget(self.gain_value); tl.addWidget(self.gain_reset)
        cl.addWidget(top)
        self.gain_origin = Text("", 12, TEXT_2, wrap=True); cl.addWidget(self.gain_origin)
        self.level_meter = LevelMeter(); cl.addWidget(self.level_meter)
        self.mt_verdict = Text("Clique sur « Tester le micro », puis parle normalement, à ta distance habituelle.", 13, TEXT_2, wrap=True)
        cl.addWidget(self.mt_verdict)
        self.mt_btn = Clickable(bg=ACCENT, radius=20); self.mt_btn.setFixedHeight(40)
        ml_ = hlay(self.mt_btn, (14, 0, 18, 0), 6); self.mt_btn_icon = Icon("mic", 18, ON_ACCENT); self.mt_btn_text = Text("Tester le micro", 14, ON_ACCENT, 600)
        ml_.addWidget(self.mt_btn_icon); ml_.addWidget(self.mt_btn_text); self.mt_btn.clicked.connect(self.toggle_mic_test)
        self.rec_btn = self._small_btn("fiber_manual_record", "S'enregistrer et s'écouter (4 s)"); self.rec_btn.clicked.connect(self.start_recording)
        cl.addWidget(row(self.mt_btn, self.rec_btn, None, spacing=8))
        cl.addWidget(Text("Règle le curseur pour que la barre reste dans le vert quand tu parles. Le test n'enregistre rien ; "
                          "« S'enregistrer et s'écouter » garde 4 secondes en mémoire, te les rejoue tel qu'Athena les entend, puis les oublie. "
                          "Pendant un test, le micro d'Athena est mis en pause.", 12, TEXT_2, wrap=True))
        lay.addWidget(card)
        self.mt_timer = QTimer(self); self.mt_timer.setInterval(50); self.mt_timer.timeout.connect(self._mt_tick)
        self.gain_timer = QTimer(self); self.gain_timer.setSingleShot(True); self.gain_timer.setInterval(500); self.gain_timer.timeout.connect(self._save_gain)
        lay.addSpacing(4)
        self.st_apply = Clickable(bg=ACCENT, radius=22); self.st_apply.setFixedHeight(44)
        hlay(self.st_apply, (24, 0, 24, 0)).addWidget(Text("Appliquer", 15, ON_ACCENT, 600))
        self.st_apply.clicked.connect(self.apply_settings_audio)
        lay.addWidget(row(self.st_apply, None))
        self.st_audio_msg = Text("", 13, TEXT_2, wrap=True); self.st_audio_msg.hide(); lay.addWidget(self.st_audio_msg)
        self.audio_note = Text("", 13, TEXT_2, wrap=True); lay.addWidget(self.audio_note)

    def _page_places(self, lay):
        lay.addWidget(self._label("Ta ville"))
        self.place_summary = Text("", 17, TEXT, 600, wrap=True); lay.addWidget(self.place_summary)
        lay.addWidget(Text("Elle sert à la météo, aux routines et aux offres d'emploi quand tu ne dis pas d'autre ville. Pour en changer, cherche-la ci-dessous.", 14, TEXT_2, wrap=True))
        line = QWidget(); ll = hlay(line, (0, 0, 0, 0), 8)
        self.pc_input = QLineEdit(); self.pc_input.setMaxLength(80); self.pc_input.setStyleSheet(self._input_css())
        self.pc_input.setPlaceholderText("Nom de la ville, par exemple Bordeaux"); self.pc_input.setFixedHeight(40)
        self.pc_input.returnPressed.connect(self.search_places)
        ll.addWidget(self.pc_input, 1)
        self.pc_search_btn = Clickable(bg=ACCENT, radius=20); self.pc_search_btn.setFixedHeight(40)
        hlay(self.pc_search_btn, (18, 0, 18, 0)).addWidget(Text("Chercher", 14, ON_ACCENT, 600))
        self.pc_search_btn.clicked.connect(self.search_places); ll.addWidget(self.pc_search_btn)
        lay.addWidget(line)
        self.pc_list_w = QWidget(); self.pc_list = vlay(self.pc_list_w, (0, 0, 0, 0), 8); lay.addWidget(self.pc_list_w)
        self.pc_note = Text("", 13, ACCENT, wrap=True); self.pc_note.hide(); lay.addWidget(self.pc_note)
        lay.addWidget(Text("Recherche par le service gratuit Open-Meteo (seul le nom tapé lui est envoyé).", 12, TEXT_2, wrap=True))

    def _page_models(self, lay):
        lay.addWidget(self._label("Modèle utilisé"))
        self.model_summary = Text("", 15, TEXT, 600, wrap=True); lay.addWidget(self.model_summary)
        lay.addWidget(Text("C'est lui qui écrit les réponses d'Athena. Le changement prend quelques secondes et ta discussion continue.", 14, TEXT_2, wrap=True))
        self.md_list_w = QWidget(); self.md_list = vlay(self.md_list_w, (0, 0, 0, 0), 10); lay.addWidget(self.md_list_w)
        self.md_note = Text("", 13, ACCENT, wrap=True); self.md_note.hide(); lay.addWidget(self.md_note)
        lay.addWidget(Text("Un téléchargement continue si tu fermes cette fenêtre. Fermer Athena l'arrête : il reprendra où il en était.", 12, TEXT_2, wrap=True))

    def _page_routines(self, lay):
        lay.addWidget(Text("Une routine enchaîne ce que tu veux (météo, agenda, mails, actualités…) quand tu dis sa phrase, par exemple « routine du matin ».", 14, TEXT_2, wrap=True))
        self.st_rt_note = Text("", 13, TEXT_2, wrap=True); self.st_rt_note.hide(); lay.addWidget(self.st_rt_note)
        self.st_rt_w = QWidget(); self.st_rt_lay = vlay(self.st_rt_w, (0, 0, 0, 0), 8); lay.addWidget(self.st_rt_w)
        self.st_rt_new = Clickable(bg=ACCENT, radius=20); self.st_rt_new.setFixedHeight(40)
        nl = hlay(self.st_rt_new, (12, 0, 16, 0), 6); nl.addWidget(Icon("add", 18, ON_ACCENT)); nl.addWidget(Text("Nouvelle routine", 14, ON_ACCENT, 600))
        self.st_rt_new.clicked.connect(lambda: self.open_routines(new=True))
        self.st_rt_manage = Clickable(border="#5A5F67", radius=20); self.st_rt_manage.setFixedHeight(40)
        gl = hlay(self.st_rt_manage, (16, 0, 16, 0), 6); gl.addWidget(Text("Modifier mes routines", 14, TEXT, 600))
        self.st_rt_manage.clicked.connect(lambda: self.open_routines())
        self.st_rt_foot = row(self.st_rt_new, self.st_rt_manage, None, spacing=8); lay.addWidget(self.st_rt_foot)

    def _page_display(self, lay):
        lay.addWidget(Text("Ce qui s'affiche autour de la conversation. Gardé d'un lancement à l'autre.", 14, TEXT_2, wrap=True))
        self.tokens_switch = Switch(self.show_tokens); self.tokens_switch.toggled.connect(self.toggle_tokens)
        card = Box(bg=SURFACE, border=BORDER, radius=14); cl = hlay(card, (16, 12, 16, 12), 12)
        col = QWidget(); vl = vlay(col, (0, 0, 0, 0), 2)
        vl.addWidget(Text("Compteur de tokens", 15, TEXT, 600)); vl.addWidget(Text("En haut de la colonne des discussions, à gauche.", 13, TEXT_2, wrap=True))
        cl.addWidget(col, 1); cl.addWidget(self.tokens_switch, 0, Qt.AlignVCenter)
        lay.addWidget(card)
        lay.addWidget(Text("Les compteurs Tavily et Brave s'allument ou s'éteignent dans l'onglet « Clés et services », avec leur clé.", 13, TEXT_2, wrap=True))

    def show_tab(self, key, load=True):
        if key not in self.st_pages: key = "audio"
        if key != "audio" and self.mt_mode: self.stop_mic_test()
        self.st_tab = key
        for k, (b, bar, ic, tx) in self.st_buttons.items():
            on = k == key
            b.style(bg=SURFACE if on else None); bar.style(bg=ACCENT if on else None)
            ic.set_color(ACCENT if on else TEXT_2); tx.set_color(TEXT if on else TEXT_2)
        self.st_title.setText(self.ST_TITLES[key])
        self.st_stack.setCurrentWidget(self.st_pages[key])
        if not load: return
        if key == "audio":
            self.st_in.blockSignals(True)
            self._fill_audio_combos(self.st_in, self.st_out)
            self.st_in.blockSignals(False)
            self.st_audio_msg.hide(); self.refresh_gain_ui()
        elif key == "lieu":
            self.pc_input.setFocus()
        elif key == "modele":
            self.load_models()
        elif key == "routines":
            self.refresh_routines_summary()
        elif key == "services":
            self.refresh_services()
        elif key == "apropos":
            self.refresh_updates()

    # ---------- onglet Audio : tester la sortie, tester et régler le micro
    def _small_btn(self, icon, label):
        b = Clickable(border="#5A5F67", radius=20); b.setFixedHeight(40)
        h = hlay(b, (14, 0, 16, 0), 6); h.addWidget(Icon(icon, 18, ACCENT)); h.addWidget(Text(label, 14, TEXT, 600))
        return b

    def _combo_name(self, dd):
        d = dd.currentData()
        return "" if d in (None, DEFAULT_KEY) else d

    def on_settings_mic_changed(self, *_):
        if self.mt_mode: self.stop_mic_test()
        self.refresh_gain_ui()

    def refresh_gain_ui(self):
        """Curseur placé sur le volume actuel du micro choisi dans la liste (réglé dans Athena, profil de config.toml ou défaut)."""
        name = self._combo_name(self.st_in)
        mic, _vosk, origin = engine.mic_gains(name, name or self._default_in)
        self.gain_slider.blockSignals(True)
        self.gain_slider.setValue(max(2, min(40, round(mic * 2))))
        self.gain_slider.blockSignals(False)
        self.mt_gain = self.gain_slider.value() / 2
        self.gain_value.setText(f"x{self.mt_gain:g}")
        self.gain_origin.setText("Réglé dans Athena pour ce micro." if origin == "athena" else
                                 f"Volume du profil « {origin[7:]} » de config.toml." if origin.startswith("profil:") else
                                 "Volume par défaut (config.toml).")
        self.gain_reset.setVisible(origin == "athena")
        if not self.mt_mode:                                # verdict d'un test précédent : il ne vaut plus pour ce micro
            self.mt_verdict.set_color(TEXT_2); self.mt_verdict.setText("Clique sur « Tester le micro », puis parle normalement, à ta distance habituelle.")
            self.level_meter.set_level(LevelMeter.FLOOR, LevelMeter.FLOOR, False)

    def on_gain_changed(self, v):
        self.mt_gain = v / 2
        self.gain_value.setText(f"x{self.mt_gain:g}")
        self.gain_timer.start()                             # enregistré une demi-seconde après le dernier mouvement

    def _save_gain(self):
        name = self._combo_name(self.st_in)
        if not engine.save_mic_gain(name, self.mt_gain):
            self.mt_verdict.setText("Le volume n'a pas pu être enregistré (prefs.json) : il ne vaudra que pour ce test."); return
        self.gain_origin.setText("Réglé dans Athena pour ce micro."); self.gain_reset.setVisible(True)
        self._apply_gain_to_engine(name)

    def reset_gain(self):
        name = self._combo_name(self.st_in)
        self.gain_timer.stop(); engine.save_mic_gain(name, None)
        self.refresh_gain_ui(); self._apply_gain_to_engine(name)

    def _apply_gain_to_engine(self, name):
        """Le moteur prend le nouveau volume tout de suite si ce micro est celui qu'il utilise (en pause pendant un test : il le prendra en repartant)."""
        if self.assistant and not self.mt_mode and name == (self.audio_in or ""):
            a, a_in, a_out = self.assistant, self.audio_in or None, self.audio_out or None
            threading.Thread(target=lambda: a.set_audio_devices(a_in, a_out), daemon=True).start()

    def test_output(self):
        name = self._combo_name(self.st_out)
        def work():
            sr = 44100
            samples = audio.make_chime(audio.WAKE_CHIME_NOTES, sr)
            try:
                try: audio.play_sound(samples, sr, device=audio.find_device(name, "max_output_channels"))
                except audio.sd.PortAudioError:
                    audio.play_sound(samples, sr, device=None)
                    self.ui_queue.put(("mic_msg", "Cette sortie ne répond pas : le son est passé par la sortie par défaut de Windows."))
            except Exception as e:
                self.ui_queue.put(("mic_msg", f"Impossible de jouer un son ({type(e).__name__})."))
        threading.Thread(target=work, daemon=True).start()

    def toggle_mic_test(self):
        if self.mt_mode == "test": self.stop_mic_test()
        elif not self.mt_mode: self._begin_mic("test")

    def start_recording(self):
        if self.mt_mode == "test": self._close_stream(); self.mt_mode = None
        if not self.mt_mode: self._begin_mic("rec")

    def _begin_mic(self, mode):
        """Met le micro d'Athena en pause s'il était allumé, puis ouvre le micro choisi pour le test."""
        if not self.mt_resume:
            self.mt_resume = bool(self.mic_on and self.assistant)
            if self.mt_resume: self.set_mic(False)
        self.mt_mode, self.mt_blocks, self.mt_rec, self.mt_hist = mode, [], [], []
        self.mt_level = LevelMeter.FLOOR
        self._refresh_mic_buttons()
        self.mt_verdict.set_color(TEXT_2)
        self.mt_verdict.setText("Ouverture du micro…")
        QTimer.singleShot(400 if self.mt_resume else 0, lambda m=mode: self._open_stream(m))

    def _open_stream(self, mode):
        if self.mt_mode != mode or self.mt_stream is not None: return
        dev = audio.find_device(self._combo_name(self.st_in), "max_input_channels")
        blocks, rec = self.mt_blocks, self.mt_rec
        def callback(indata, frames, time_info, status):
            blk = indata[:, 0].copy(); blocks.append(blk)
            if mode == "rec": rec.append(blk)
        try:
            self.mt_stream = audio.sd.InputStream(samplerate=engine.SAMPLE_RATE, channels=1, dtype="int16", blocksize=800, callback=callback, device=dev)
            self.mt_stream.start()
        except Exception as e:
            self.mt_stream = None; self.mt_mode = None
            self._mic_done(f"Impossible d'écouter ce micro ({type(e).__name__}). Vérifie qu'il est branché, ou choisis-en un autre.")
            return
        self.mt_t0 = time.monotonic()
        self.mt_verdict.setText("Parle normalement, à ta distance habituelle…" if mode == "test" else "Enregistrement : parle maintenant… 4 s")
        self.mt_timer.start()

    def _close_stream(self):
        self.mt_timer.stop()
        s, self.mt_stream = self.mt_stream, None
        if s is not None:
            try: s.stop(); s.close()
            except Exception: pass

    def stop_mic_test(self, resume=True):
        """Arrête le test ou l'enregistrement (fermeture des réglages, autre onglet, autre micro…) et rallume le micro d'Athena si besoin."""
        if self.mt_mode == "play": audio.stop_sound()
        self._close_stream()
        self.mt_mode, self.mt_rec, self.mt_blocks = None, [], []
        self.level_meter.set_level(LevelMeter.FLOOR, LevelMeter.FLOOR, False)
        self._mic_done(None, resume)

    def _mic_done(self, msg, resume=True):
        if msg:
            self.mt_verdict.set_color(ACCENT); self.mt_verdict.setText(msg)
        elif self.mt_verdict.text().startswith(("Ouverture", "Parle normalement", "Enregistrement", "Lecture")):
            self.mt_verdict.set_color(TEXT_2); self.mt_verdict.setText("Clique sur « Tester le micro », puis parle normalement, à ta distance habituelle.")
        self._refresh_mic_buttons()
        if self.mt_resume and resume and self.assistant and not self.mic_on: self.set_mic(True)
        self.mt_resume = False

    def _refresh_mic_buttons(self):
        testing = self.mt_mode == "test"
        self.mt_btn_icon.set_icon("stop" if testing else "mic")
        self.mt_btn_text.setText("Arrêter le test" if testing else "Tester le micro")
        self.mt_btn.setEnabled(self.mt_mode in (None, "test")); self.rec_btn.setEnabled(self.mt_mode in (None, "test"))
        self.rec_btn.setToolTip("En mémoire seulement : rien n'est écrit sur le disque.")

    def _mt_tick(self):
        """Toutes les 50 ms : niveau des derniers morceaux, avec le volume du curseur (comme Athena l'entendra)."""
        now = time.monotonic()
        blocks, self.mt_blocks[:] = list(self.mt_blocks), []
        for blk in blocks:
            x = blk.astype(np.float32) * self.mt_gain
            peak = float(np.max(np.abs(x))) if len(x) else 0.0
            rms = float(np.sqrt(np.mean(x * x))) if len(x) else 0.0
            db = 20 * math.log10(max(rms, 1.0) / 32768.0)
            self.mt_hist.append((now, db, peak >= 32000))
        self.mt_hist = [h for h in self.mt_hist if now - h[0] <= 2.5]
        last = self.mt_hist[-1][1] if self.mt_hist else LevelMeter.FLOOR
        self.mt_level = max(last, self.mt_level - 1.5)              # la barre redescend doucement
        recent = [h for h in self.mt_hist if now - h[0] <= 1.5]
        peak_db = max((h[1] for h in recent), default=LevelMeter.FLOOR)
        clip = any(h[2] for h in recent)
        self.level_meter.set_level(self.mt_level, peak_db, clip and self.mt_level >= LevelMeter.LOW)
        if self.mt_mode == "rec":
            left = 4.0 - (now - self.mt_t0)
            if left <= 0: self._finish_recording(); return
            self.mt_verdict.setText(f"Enregistrement : parle maintenant… {math.ceil(left)} s"); return
        if now - self.mt_t0 > 60: self.stop_mic_test(); return           # un test oublié s'arrête tout seul
        voiced = [h for h in self.mt_hist if h[1] > -50]
        if not voiced:
            self.mt_verdict.set_color(TEXT_2); self.mt_verdict.setText("Parle normalement, à ta distance habituelle…"); return
        top, sat = max(h[1] for h in voiced), any(h[2] for h in voiced)
        z = self.level_meter.zone(top, sat)
        self.mt_verdict.set_color({"haut": LevelMeter.BAD, "bon": LevelMeter.GOOD, "bas": TEXT}[z])
        self.mt_verdict.setText({"haut": "Trop fort : le son sature. Baisse le volume.",
                                 "bon": "Bon niveau : Athena t'entend bien.",
                                 "bas": "Trop faible : monte le volume (ou rapproche-toi du micro)."}[z])

    def _finish_recording(self):
        self._close_stream()
        chunks, self.mt_rec = self.mt_rec, []
        if not chunks:
            self.mt_mode = None; self._mic_done("Rien n'a été entendu : vérifie le micro choisi."); return
        sound = np.clip(np.concatenate(chunks).astype(np.float32) * self.mt_gain, -32768, 32767).astype(np.int16)
        del chunks
        self.mt_mode = "play"; self._refresh_mic_buttons()
        self.level_meter.set_level(LevelMeter.FLOOR, LevelMeter.FLOOR, False)
        self.mt_verdict.set_color(TEXT_2); self.mt_verdict.setText("Lecture de l'enregistrement…")
        out = self._combo_name(self.st_out)
        def work(sound=sound):
            msg = None
            try:
                try: audio.play_sound(sound, engine.SAMPLE_RATE, device=audio.find_device(out, "max_output_channels"))
                except audio.sd.PortAudioError: audio.play_sound(sound, engine.SAMPLE_RATE, device=None)
            except Exception as e:
                msg = f"Impossible de rejouer l'enregistrement ({type(e).__name__})."
            del sound                                                     # l'enregistrement est oublié
            self.ui_queue.put(("mic_rec_done", msg))
        threading.Thread(target=work, daemon=True).start()

    def _tab_on(self, key):
        return self.st_modal.isVisible() and self.st_tab == key

    def size_settings_box(self):
        r = self.root.rect()
        self.st_box.setFixedSize(min(880, r.width() - 48), min(640, r.height() - 48))

    def build_settings_routines(self):
        self._clear(self.st_rt_lay)
        for w in self.routine_list_widgets(): self.st_rt_lay.addWidget(w)
        self.st_rt_foot.setVisible(bool(self.rtm_items))
        self.st_rt_new.setVisible(len(self.rtm_items) < routines_mod.MAX_ROUTINES)

    # ---------- menu déroulant « Rappels »
    REM_W = 440

    def _build_reminders(self, root):
        self.rem_overlay = ClearOverlay(root); self.rem_overlay.clicked.connect(self.close_reminders)
        self.rem_panel = Box(bg=PANEL, border=BORDER, radius=14); self.rem_panel.setParent(root); self.rem_panel.setFixedWidth(self.REM_W); self.rem_panel.hide()
        pl = vlay(self.rem_panel, (16, 14, 16, 14), 10)
        head = QWidget(); hh = hlay(head, (0, 0, 0, 0), 8)
        hh.addWidget(Text("Rappels et minuteurs", 16, TEXT, 600)); hh.addStretch(1)
        close = IconButton("close", 18, TEXT_2, 32, "Fermer"); close.clicked.connect(self.close_reminders); hh.addWidget(close)
        pl.addWidget(head)
        self.rem_scroll = self._scroll_area()
        self.rem_inner = FlowInner(); self.rem_lay = vlay(self.rem_inner, (0, 0, 6, 0), 8); self.rem_lay.addStretch(1)
        self.rem_scroll.setWidget(self.rem_inner)
        pl.addWidget(self.rem_scroll, 1)
        self.rem_note = Text("Tu peux aussi le dire à Athena : « supprime le premier rappel », « rappelle-moi dans 2 jours de… ».", 12, TEXT_2, wrap=True)
        pl.addWidget(self.rem_note)

    @staticmethod
    def _combo_css(pad="10px 12px"):
        return (f"QComboBox {{ background: {SURFACE}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 8px; padding: {pad}; font-size: 14px; }}"
                f"QComboBox::drop-down {{ border: none; width: 28px; }}"
                f"QComboBox QAbstractItemView {{ background: {PANEL}; color: {TEXT}; border: 1px solid {BORDER}; selection-background-color: {ACCENT}; selection-color: {ON_ACCENT}; outline: none; }}")

    def _input_css(self):
        return (f"QLineEdit {{ background: {SURFACE}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 8px; padding: 7px 10px; font-size: 14px; "
                f"selection-background-color: {ACCENT}; selection-color: {ON_ACCENT}; }} QLineEdit:focus {{ border: 1px solid {ACCENT}; }}")

    @staticmethod
    def rem_item_ok(it):
        return (isinstance(it, dict) and isinstance(it.get("id"), str) and isinstance(it.get("text"), str)
                and it.get("kind") in ("rappel", "minuteur", "reveil") and isinstance(it.get("due"), (int, float)))

    def refresh_reminders(self, items):
        """Liste reçue du moteur (au démarrage, à chaque ajout / suppression / sonnerie) : met à jour le compteur et le menu."""
        self.rem_items = [dict(i) for i in items if self.rem_item_ok(i)] if isinstance(items, list) else []
        n = len(self.rem_items)
        self.rem_count.setVisible(n > 0); self.rem_count_text.setText(str(n))
        self.fit_header()                                # jamais rognée : c'est la pastille d'état qui cède
        if self.rem_editing and not any(i["id"] == self.rem_editing for i in self.rem_items): self.rem_editing = None
        if self.rem_panel.isVisible(): self.build_reminders_list()

    def build_reminders_list(self):
        while self.rem_lay.count() > 1:
            wdg = self.rem_lay.takeAt(0).widget()
            if wdg is not None: wdg.setParent(None); wdg.deleteLater()
        now = datetime.datetime.now()
        if not self.rem_items:
            self.rem_lay.insertWidget(0, Text("Aucun rappel ni minuteur en cours.", 14, TEXT_2))
        for k, it in enumerate(self.rem_items):
            self.rem_lay.insertWidget(k, self.rem_edit_form(it) if it["id"] == self.rem_editing else self.rem_row(it, now))
        self.fit_reminders()

    def fit_reminders(self):
        """Hauteur du menu d'après son contenu réel (textes qui passent à la ligne, formulaire, message d'erreur)."""
        inner_w = self.REM_W - 32 - 10                       # largeur du contenu : panneau, marges et barre de défilement
        content = 0
        for i in range(self.rem_lay.count() - 1):
            wdg = self.rem_lay.itemAt(i).widget()
            if wdg is None: continue
            if wdg.layout() is not None: wdg.layout().activate()
            h = wdg.heightForWidth(inner_w)
            content += (h if h > 0 else wdg.sizeHint().height()) + 8
        scroll_h = max(40, min(380, content + 2))
        self.rem_scroll.setFixedHeight(scroll_h)
        note_h = self.rem_note.heightForWidth(self.REM_W - 32)
        self.rem_panel.setFixedHeight(14 + 32 + 10 + scroll_h + 10 + max(note_h, 16) + 14)
        self.position_reminders()

    def rem_row(self, it, now):
        r = Box(bg=SURFACE, border=BORDER, radius=12); rl = hlay(r, (12, 8, 6, 8), 8)
        rl.addWidget(Icon("timer_outlined" if it["kind"] == "minuteur" else "alarm_outlined", 20, ACCENT), 0, Qt.AlignTop)
        col = QWidget(); cl = vlay(col, (0, 0, 0, 0), 1)
        cl.addWidget(ElideLabel(it["text"], 14, TEXT, max_lines=2))
        try: when = reminders.describe_due(datetime.datetime.fromtimestamp(it["due"]), now)
        except (OverflowError, OSError, ValueError): when = "date inconnue"
        cl.addWidget(Text(when, 12, TEXT_2, wrap=True))
        rl.addWidget(col, 1)
        ed = IconButton("edit_outlined", 18, TEXT_2, 34, "Modifier le texte ou l'heure")
        de = IconButton("delete_outline", 18, TEXT_2, 34, "Supprimer")
        ed.clicked.connect(lambda i=it["id"]: self.rem_start_edit(i)); de.clicked.connect(lambda i=it["id"]: self.rem_delete(i))
        rl.addWidget(ed); rl.addWidget(de)
        return r

    def rem_edit_form(self, it):
        f = Box(bg=SURFACE, border=ACCENT, radius=12); fl = vlay(f, (12, 10, 12, 10), 6)
        fl.addWidget(Text("Modifier", 12, ACCENT, 600))
        self.rem_text_in = QLineEdit(it["text"]); self.rem_text_in.setStyleSheet(self._input_css()); self.rem_text_in.setMaxLength(200)
        when = datetime.datetime.fromtimestamp(it["due"])
        self.rem_date_in = QLineEdit(when.strftime("%d/%m/%Y")); self.rem_time_in = QLineEdit(when.strftime("%H:%M"))
        for e in (self.rem_date_in, self.rem_time_in): e.setStyleSheet(self._input_css())
        self.rem_date_in.setPlaceholderText("jj/mm/aaaa"); self.rem_time_in.setPlaceholderText("hh:mm")
        fl.addWidget(Text("Texte", 12, TEXT_2)); fl.addWidget(self.rem_text_in)
        dt = QWidget(); dl = hlay(dt, (0, 0, 0, 0), 10)
        c1 = QWidget(); l1 = vlay(c1, (0, 0, 0, 0), 4); l1.addWidget(Text("Date", 12, TEXT_2)); l1.addWidget(self.rem_date_in)
        c2 = QWidget(); l2 = vlay(c2, (0, 0, 0, 0), 4); l2.addWidget(Text("Heure", 12, TEXT_2)); l2.addWidget(self.rem_time_in)
        dl.addWidget(c1, 3); dl.addWidget(c2, 2); fl.addWidget(dt)
        self.rem_error = Text("", 12, ACCENT, wrap=True); self.rem_error.setVisible(False); fl.addWidget(self.rem_error)
        save = Clickable(bg=ACCENT, radius=18); save.setFixedHeight(36); hlay(save, (18, 0, 18, 0)).addWidget(Text("Enregistrer", 14, ON_ACCENT, 600))
        cancel = Clickable(border=BORDER, radius=18); cancel.setFixedHeight(36); hlay(cancel, (18, 0, 18, 0)).addWidget(Text("Annuler", 14, TEXT, 500))
        save.clicked.connect(lambda i=it["id"]: self.rem_save(i)); cancel.clicked.connect(self.rem_cancel_edit)
        for e in (self.rem_text_in, self.rem_date_in, self.rem_time_in): e.returnPressed.connect(lambda i=it["id"]: self.rem_save(i))
        fl.addWidget(row(save, cancel, None, spacing=8))
        return f

    def _rem_show_error(self):
        self.rem_error.setVisible(True); self.fit_reminders(); self.position_reminders()

    def rem_start_edit(self, rid):
        self.rem_editing = rid; self.build_reminders_list()
        self.rem_text_in.setFocus(); self.rem_text_in.selectAll()

    def rem_cancel_edit(self):
        self.rem_editing = None; self.build_reminders_list()

    def rem_save(self, rid):
        if not self.assistant:
            self.rem_error.setText("Athena est arrêtée : clique sur « Relancer »."); self._rem_show_error(); return
        try:
            due = reminders.parse_edit_datetime(self.rem_date_in.text(), self.rem_time_in.text())
        except ValueError as e:
            msg = str(e); self.rem_error.setText(msg[:1].upper() + msg[1:] + "."); self._rem_show_error(); return
        ok, msg = self.assistant.edit_reminder(rid, self.rem_text_in.text(), due.timestamp())
        if not ok:
            self.rem_error.setText(msg); self._rem_show_error(); return
        self.rem_editing = None
        for it in self.rem_items:                         # affichage immédiat (le moteur renverra aussi la liste à jour)
            if it["id"] == rid: it["text"], it["due"] = " ".join(self.rem_text_in.text().split()), due.timestamp()
        self.rem_items.sort(key=lambda i: i["due"]); self.build_reminders_list()

    def rem_delete(self, rid):
        if not self.assistant: self.flash_hint("Athena est arrêtée : clique sur « Relancer »."); return
        self.assistant.delete_reminder(rid)
        self.rem_items = [i for i in self.rem_items if i["id"] != rid]
        if self.rem_editing == rid: self.rem_editing = None
        self.refresh_reminders(self.rem_items)

    def position_reminders(self):
        """Le menu s'ouvre juste sous la pastille « Rappels », sans dépasser de la fenêtre."""
        top = self.rem_pill.mapTo(self.root, QPoint(0, self.rem_pill.height() + 6))
        x = max(8, min(top.x(), self.root.width() - self.REM_W - 8))
        self.rem_panel.move(x, top.y())

    def toggle_reminders(self):
        if self.rem_panel.isVisible(): self.close_reminders()
        else: self.open_reminders()

    def open_reminders(self):
        self.rem_editing = None
        if hasattr(self, "rtm_panel"): self.close_routines_menu()
        self.rem_overlay.setGeometry(self.root.rect()); self.rem_overlay.show(); self.rem_overlay.raise_()
        self.build_reminders_list()
        self.rem_panel.show(); self.rem_panel.raise_(); self.position_reminders()

    def close_reminders(self):
        self.rem_editing = None; self.rem_overlay.hide(); self.rem_panel.hide()

    def _build_audio_modal(self, root):
        self.audio_modal = ClickOverlay(root)
        ml = vlay(self.audio_modal); ml.addStretch(1)
        self.audio_box = Box(bg=PANEL, border=BORDER, radius=16); self.audio_box.setFixedWidth(460)
        bl = vlay(self.audio_box, (24, 24, 24, 24), 18)
        bl.addWidget(Text("Audio", 20, TEXT, 600))
        bl.addWidget(Text("Choisis le micro et la sortie audio pour parler avec Athena. Tu pourras les changer dans les réglages (⚙).", 14, TEXT_2, wrap=True))
        combo_css = self._combo_css()
        self.dd_in, self.dd_out = NoWheelCombo(), NoWheelCombo()
        for label, dd in (("Micro", self.dd_in), ("Sortie audio", self.dd_out)):
            dd.setStyleSheet(combo_css); dd.setFont(make_font(14))
            bl.addWidget(Text(label, 12, TEXT_2)); bl.addWidget(dd)
        cancel = Clickable(radius=22); cancel.setFixedHeight(44); hlay(cancel, (20, 0, 20, 0)).addWidget(Text("Annuler", 15, TEXT_2, 500))
        ok = Clickable(bg=ACCENT, radius=22); ok.setFixedHeight(44); hlay(ok, (24, 0, 24, 0)).addWidget(Text("Valider", 15, ON_ACCENT, 600))
        cancel.clicked.connect(self.cancel_audio); ok.clicked.connect(self.validate_audio)
        bl.addWidget(row(None, cancel, ok, spacing=8))
        center = QWidget(); cl = hlay(center); cl.addStretch(1); cl.addWidget(self.audio_box); cl.addStretch(1)
        ml.addWidget(center); ml.addStretch(1)
        self.audio_modal.clicked.connect(lambda: None)      # un clic à côté de la fenêtre ne la ferme pas (comme avant)

    # ---------- onglet « Lieu »
    def refresh_place_summary(self):
        self.place_summary.setText(engine.home_place()["name"] or "Aucune ville choisie")

    def places_note(self, msg):
        self.pc_note.setText(msg); self.pc_note.setVisible(bool(msg))

    def search_places(self):
        q = self.pc_input.text().strip()
        if len(q) < 2:
            self.places_note("Tape au moins 2 lettres du nom de la ville."); return
        self.pc_query = q; self.places_note("")
        self._clear(self.pc_list); self.pc_list.addWidget(Text("Recherche…", 14, TEXT_2))

        def work():
            try: res = {"query": q, "results": meteo.search_places(q)}
            except meteo.MeteoError as e: res = {"query": q, "error": str(e)}
            self.ui_queue.put(("places", res))
        threading.Thread(target=work, daemon=True).start()

    def render_places(self, data):
        if not isinstance(data, dict) or data.get("query") != self.pc_query: return      # réponse d'une recherche plus ancienne
        self._clear(self.pc_list)
        if data.get("error"):
            self.places_note(f"Recherche impossible : {data['error']}. Vérifie ta connexion puis réessaie."); return
        results = [r for r in (data.get("results") or []) if isinstance(r, dict)]
        if not results:
            self.places_note(f"Aucune ville trouvée pour « {data['query']} ». Vérifie l'orthographe."); return
        current = engine.home_place()
        for r in results[:5]:
            try: lat, lon, name = float(r["lat"]), float(r["lon"]), str(r["name"])
            except (KeyError, TypeError, ValueError): continue
            is_current = name == current["name"] and abs(lat - float(current["lat"] or 0)) < 0.01 and abs(lon - float(current["lon"] or 0)) < 0.01
            card = Box(bg=SURFACE, border=ACCENT if is_current else BORDER, radius=14)
            cl = hlay(card, (16, 10, 12, 10), 10)
            col = QWidget(); vl = vlay(col, (0, 0, 0, 0), 2)
            vl.addWidget(Text(name, 15, TEXT, 600))
            if r.get("detail"): vl.addWidget(Text(str(r["detail"]), 13, TEXT_2, wrap=True))
            cl.addWidget(col, 1)
            if is_current:
                tag = Box(bg=ACCENT, radius=9); hlay(tag, (8, 2, 8, 2)).addWidget(Text("Ta ville", 11, ON_ACCENT, 600)); cl.addWidget(tag, 0, Qt.AlignVCenter)
            else:
                b = Clickable(bg=ACCENT, radius=17); b.setFixedHeight(34); hlay(b, (16, 0, 16, 0)).addWidget(Text("Choisir", 13, ON_ACCENT, 600))
                b.clicked.connect(lambda n=name, la=lat, lo=lon: self.choose_place(n, la, lo)); cl.addWidget(b, 0, Qt.AlignVCenter)
            self.pc_list.addWidget(card)

    def choose_place(self, name, lat, lon):
        try: saved = engine.set_home_place(name, lat, lon)
        except ValueError:
            self.places_note("Ce lieu n'est pas valable : choisis-en un autre."); return
        self.refresh_place_summary(); self._clear(self.pc_list); self.pc_input.clear(); self.pc_query = ""
        self.flash_hint(f"Ta ville est maintenant {name}." if saved else
                        f"Ta ville est {name} jusqu'à la fermeture d'Athena : config.toml n'a pas pu être modifié.")

    # ---------- onglet « Modèle »
    def refresh_model_summary(self):
        name = engine.MODEL_NAME
        base = next((m for m in engine.KNOWN_MODELS if m["name"] == name), None)
        text = f"{name} · {base['label'].lower()}" if base else f"{name} · choisi dans config.toml"
        if self.pull:
            pct = int(100 * self.pull["done"] / self.pull["total"]) if self.pull.get("total") else 0
            text += f"\nTéléchargement de {self.pull['name']} : {pct} %"
        self.model_summary.setText(text)

    def load_models(self):
        """Onglet ouvert : montre ce qu'on sait déjà, puis redemande à Ollama les modèles installés."""
        self.md_note.hide()
        self.render_models(loading=self.md_info is None)
        threading.Thread(target=lambda: self.ui_queue.put(("models", engine.models_info())), daemon=True).start()

    def models_note(self, msg):
        self.md_note.setText(msg); self.md_note.setVisible(bool(msg))

    def render_models(self, loading=False):
        self._clear(self.md_list); self.md_prog = {}
        if loading or self.md_info is None:
            self.md_list.addWidget(Text("Recherche des modèles installés…", 14, TEXT_2)); return
        info = self.md_info
        if not info.get("ollama"):
            self.md_list.addWidget(Text("Ollama ne répond pas : impossible de voir ou de télécharger les modèles. Relance Athena, puis réessaie.", 14, ACCENT, wrap=True))
        for m in info.get("models", []):
            self.md_list.addWidget(self._model_card(m, info.get("ollama")))

    def _model_card(self, m, ollama):
        name, current = m["name"], m.get("current")
        card = Box(bg=SURFACE, border=ACCENT if current else BORDER, radius=14)
        cl = vlay(card, (16, 14, 16, 14), 6)
        top = QWidget(); tl = hlay(top, (0, 0, 0, 0), 8)
        tl.addWidget(Text(name, 15, TEXT, 600))
        if current:
            tag = Box(bg=ACCENT, radius=9); hlay(tag, (8, 2, 8, 2)).addWidget(Text("Utilisé", 11, ON_ACCENT, 600)); tl.addWidget(tag)
        tl.addStretch(1)
        pulling = self.pull is not None and self.pull["name"] == name
        if ollama and not current and not m.get("custom"):
            if m.get("installed"):
                b = Clickable(bg=ACCENT, radius=17); b.setFixedHeight(34); hlay(b, (16, 0, 16, 0)).addWidget(Text("Utiliser", 13, ON_ACCENT, 600))
                b.clicked.connect(lambda n=name: self.use_model(n)); tl.addWidget(b)
            elif pulling:
                b = Clickable(border="#5A5F67", radius=17); b.setFixedHeight(34); hlay(b, (16, 0, 16, 0)).addWidget(Text("Annuler", 13, TEXT, 600))
                b.clicked.connect(self.cancel_pull); tl.addWidget(b)
            else:
                b = Clickable(border="#5A5F67", radius=17); b.setFixedHeight(34)
                bh = hlay(b, (14, 0, 16, 0), 6); bh.addWidget(Icon("download", 16, ACCENT)); bh.addWidget(Text("Télécharger", 13, TEXT, 600))
                b.clicked.connect(lambda n=name: self.download_model(n)); tl.addWidget(b)
        cl.addWidget(top)
        if m.get("installed") and m.get("size"): size = f"{_go(m['size'])} sur le disque"
        elif m.get("download_gb"): size = f"~{str(m['download_gb']).replace('.', ',')} Go à télécharger"
        else: size = ""
        vram = f"~{str(m['vram_gb']).replace('.', ',')} Go de mémoire graphique" if m.get("vram_gb") else ""
        facts = " · ".join(x for x in (size, vram) if x)
        if facts: cl.addWidget(Text(facts, 12, TEXT_2))
        cl.addWidget(Text(f"{m.get('label', '')}. {m.get('detail', '')}", 13, TEXT_2, wrap=True))
        if pulling:
            bar = ProgressBar(); lab = Text("", 12, TEXT_2)
            cl.addWidget(bar); cl.addWidget(lab)
            self.md_prog[name] = (bar, lab); self.update_pull_widgets()
        elif self.pull_error.get(name):
            cl.addWidget(Text(self.pull_error[name], 12, ACCENT, wrap=True))
        return card

    def update_pull_widgets(self):
        if not self.pull: return
        w = self.md_prog.get(self.pull["name"])
        if w:
            bar, lab = w
            done, total = self.pull.get("done", 0), self.pull.get("total", 0)
            bar.set_value(done / total if total else 0)
            if self.pull.get("cancelling"): lab.setText("Annulation…")
            elif total: lab.setText(f"{_go(done)} / {_go(total)} · {int(100 * done / total)} %")
            else: lab.setText("Préparation du téléchargement…")
        self.refresh_model_summary()

    def _busy(self):
        return self.current_turn is not None or self.routine_active

    def use_model(self, name):
        if self._busy():
            self.models_note("Attends la fin de la réponse en cours (ou clique sur Stop) avant de changer de modèle."); return
        if self.assistant is None:                      # Athena arrêtée : le modèle sera chargé au prochain démarrage
            engine.set_model_name(name); saved = engine.save_model_choice(name)
            self.refresh_model_summary(); self.md_info = None; self.load_models()
            self.models_note(f"{name} sera chargé quand tu cliqueras sur « Relancer »." + ("" if saved else " (Pas enregistré dans config.toml.)"))
            return
        self.close_settings()
        self.show_loading("modele", f"Chargement du modèle…\n{name}", fade_in=True)
        a = self.assistant
        threading.Thread(target=lambda: self.ui_queue.put(("model_switch", a.switch_model(name))), daemon=True).start()

    def download_model(self, name):
        if self.pull:
            self.models_note(f"Un téléchargement est déjà en cours ({self.pull['name']}) : attends qu'il finisse ou annule-le."); return
        self.pull_error.pop(name, None); self.models_note("")
        cancel = threading.Event()
        self.pull = {"name": name, "done": 0, "total": 0, "cancel": cancel}
        self.render_models()
        def work():
            def progress(done, total, status): self.ui_queue.put(("pull", {"name": name, "done": done, "total": total}))
            try: res = {"name": name, "ok": engine.pull_model(name, progress, cancel), "error": None}
            except engine.ModelError as e: res = {"name": name, "ok": False, "error": str(e)}
            except Exception as e: res = {"name": name, "ok": False, "error": f"Téléchargement impossible ({type(e).__name__})."}
            self.ui_queue.put(("pull_done", res))
        threading.Thread(target=work, daemon=True).start()
        print(f"[Modèle] téléchargement de {name}…")

    def cancel_pull(self):
        if self.pull:
            self.pull["cancel"].set(); self.pull["cancelling"] = True; self.update_pull_widgets()

    # ---------- fenêtre « Mes routines »
    RT_HELP = {"meteo": "Prévisions du jour (Open-Meteo). Vide = ta ville (config.toml).",
               "agenda": "Tes rendez-vous Google Agenda. Privé : jamais dans le journal.",
               "mails": "Nombre de mails non lus par boîte, avec le bouton de ta messagerie.",
               "emploi": "Offres autour de ta ville, comme « cherche un job ».",
               "actu": "Une recherche web, résumée par Athena d'après les résultats (1 crédit Brave ou Tavily). Avec des sites : seulement leurs pages. "
                       "À voix haute, Athena ne lit que les 2 premières phrases.",
               "rappels": "Tes rappels, minuteurs et réveils du jour. Privé : jamais dans le journal.",
               "news_ia": "Nouveaux modèles d'IA qui tiennent sur ta carte, et articles.",
               "message": "Un texte à toi, affiché et dit tel quel."}
    RT_EXAMPLE = {"ville": "ex. : Lyon", "metier": "ex. : cariste", "titre": "ex. : Football", "recherche": "ex. : résultats ligue 1 football",
                  "texte": "ex. : Pense à boire un verre d'eau.", "sites": "ex. : cieletespace.fr, esa.int, nasa.gov"}

    def _build_routines_modal(self, root):
        self.rt_items, self.rt_sel = [], 0
        self.rt_modal = ClickOverlay(root)
        ml = vlay(self.rt_modal); ml.addStretch(1)
        self.rt_box = Box(bg=PANEL, border=BORDER, radius=16)
        bl = vlay(self.rt_box, (24, 20, 24, 20), 12)
        head = QWidget(); hh = hlay(head, (0, 0, 0, 0), 8)
        hh.addWidget(Text("Mes routines", 20, TEXT, 600)); hh.addStretch(1)
        close = IconButton("close", 22, TEXT_2, 40, "Fermer sans enregistrer"); close.clicked.connect(self.close_routines); hh.addWidget(close)
        bl.addWidget(head)
        bl.addWidget(Text("Dis ou écris une des phrases d'une routine : Athena enchaîne ses parties, dans l'ordre, chacune dans son bloc. "
                          "« stop » l'arrête à tout moment.", 13, TEXT_2, wrap=True))
        self.rt_tabs = QWidget(); self.rt_tabs_lay = FlowLayout(8); self.rt_tabs.setLayout(self.rt_tabs_lay)
        bl.addWidget(self.rt_tabs)
        self.rt_scroll = self._scroll_area()
        self.rt_inner = FlowInner(); self.rt_lay = vlay(self.rt_inner, (0, 4, 10, 4), 10)
        self.rt_scroll.setWidget(self.rt_inner)
        bl.addWidget(self.rt_scroll, 1)
        self.rt_error = Text("", 13, ACCENT, wrap=True); self.rt_error.setVisible(False); bl.addWidget(self.rt_error)
        self.rt_delete = Clickable(radius=22); self.rt_delete.setFixedHeight(44)
        dl = hlay(self.rt_delete, (14, 0, 16, 0), 6); dl.addWidget(Icon("delete_outline", 18, TEXT_2)); dl.addWidget(Text("Supprimer la routine", 14, TEXT_2, 500))
        self.rt_delete.clicked.connect(self.delete_routine)
        cancel = Clickable(radius=22); cancel.setFixedHeight(44); hlay(cancel, (18, 0, 18, 0)).addWidget(Text("Annuler", 15, TEXT_2, 500))
        save = Clickable(border="#5A5F67", radius=22); save.setFixedHeight(44); hlay(save, (20, 0, 20, 0)).addWidget(Text("Enregistrer", 15, TEXT, 600))
        run = Clickable(bg=ACCENT, radius=22); run.setFixedHeight(44)
        rl = hlay(run, (16, 0, 20, 0), 6); rl.addWidget(Icon("play_arrow", 20, ON_ACCENT)); rl.addWidget(Text("Enregistrer et lancer", 15, ON_ACCENT, 600))
        cancel.clicked.connect(self.close_routines); save.clicked.connect(lambda: self.save_routines(False)); run.clicked.connect(lambda: self.save_routines(True))
        bl.addWidget(row(self.rt_delete, None, cancel, save, run, spacing=8))
        center = QWidget(); cl = hlay(center); cl.addStretch(1); cl.addWidget(self.rt_box); cl.addStretch(1)
        ml.addWidget(center); ml.addStretch(1)
        self.rt_modal.clicked.connect(lambda: None)        # un clic à côté ne ferme pas (on perdrait les changements)

    def size_routines_box(self):
        r = self.root.rect()
        self.rt_box.setFixedSize(max(560, min(780, r.width() - 48)), max(420, min(820, r.height() - 48)))

    def refresh_routines_summary(self):
        try:
            items, custom = engine.routines_for_editor()
        except Exception:
            items, custom = [], False
        self.rtm_items = items
        if hasattr(self, "st_rt_lay"):
            self.st_rt_note.setVisible(False)
            self.build_settings_routines()
        if hasattr(self, "rtm_count"):
            self.rtm_count.setVisible(bool(items)); self.rtm_count_text.setText(str(len(items)))
            self.fit_header()
        if hasattr(self, "rtm_panel") and self.rtm_panel.isVisible(): self.build_routines_menu()

    # ---------- menu déroulant « Routines »
    def _build_routines_menu(self, root):
        self.rtm_overlay = ClearOverlay(root); self.rtm_overlay.clicked.connect(self.close_routines_menu)
        self.rtm_panel = Box(bg=PANEL, border=BORDER, radius=14); self.rtm_panel.setParent(root); self.rtm_panel.setFixedWidth(self.REM_W); self.rtm_panel.hide()
        pl = vlay(self.rtm_panel, (16, 14, 16, 14), 10)
        head = QWidget(); hh = hlay(head, (0, 0, 0, 0), 8)
        hh.addWidget(Text("Mes routines", 16, TEXT, 600)); hh.addStretch(1)
        close = IconButton("close", 18, TEXT_2, 32, "Fermer"); close.clicked.connect(self.close_routines_menu); hh.addWidget(close)
        pl.addWidget(head)
        self.rtm_scroll = self._scroll_area()
        self.rtm_inner = FlowInner(); self.rtm_lay = vlay(self.rtm_inner, (0, 0, 6, 0), 8); self.rtm_lay.addStretch(1)
        self.rtm_scroll.setWidget(self.rtm_inner)
        pl.addWidget(self.rtm_scroll, 1)
        self.rtm_manage = Clickable(border="#5A5F67", radius=18); self.rtm_manage.setFixedHeight(36)
        gl = hlay(self.rtm_manage, (12, 0, 16, 0), 6); gl.addWidget(Icon("settings", 16, TEXT)); gl.addWidget(Text("Gérer mes routines", 14, TEXT, 600))
        self.rtm_manage.clicked.connect(lambda: self.open_routines())
        self.rtm_new = Clickable(radius=18); self.rtm_new.setFixedHeight(36); self.rtm_new.setToolTip("Créer une nouvelle routine")
        nl = hlay(self.rtm_new, (10, 0, 14, 0), 4); nl.addWidget(Icon("add", 18, TEXT_2)); nl.addWidget(Text("Nouvelle", 14, TEXT_2, 500))
        self.rtm_new.clicked.connect(lambda: self.open_routines(new=True))
        self.rtm_foot = row(self.rtm_manage, self.rtm_new, None, spacing=8)
        pl.addWidget(self.rtm_foot)

    def build_routines_menu(self):
        while self.rtm_lay.count() > 1:
            wdg = self.rtm_lay.takeAt(0).widget()
            if wdg is not None: wdg.hide(); wdg.setParent(None); wdg.deleteLater()
        for k, w in enumerate(self.routine_list_widgets()): self.rtm_lay.insertWidget(k, w)
        self.rtm_foot.setVisible(bool(self.rtm_items))
        self.rtm_new.setVisible(len(self.rtm_items) < routines_mod.MAX_ROUTINES)
        self.fit_routines_menu()

    def routine_list_widgets(self):
        """Lignes des routines (menu « Routines » et onglet des réglages), ou l'encart « Aucune routine »."""
        if not self.rtm_items:
            empty = Box(bg=SURFACE, border=BORDER, radius=12); el = vlay(empty, (16, 14, 16, 14), 10)
            el.addWidget(Text("Aucune routine pour l'instant.", 15, TEXT, 600))
            el.addWidget(Text("Une routine enchaîne ce que tu veux (météo, agenda, mails, actualités de tes sites préférés…) "
                              "quand tu dis sa phrase, par exemple « routine du matin ».", 13, TEXT_2, wrap=True))
            create = Clickable(bg=ACCENT, radius=18); create.setFixedHeight(36)
            cl_ = hlay(create, (12, 0, 16, 0), 6); cl_.addWidget(Icon("add", 18, ON_ACCENT)); cl_.addWidget(Text("Créer une routine", 14, ON_ACCENT, 600))
            create.clicked.connect(lambda: self.open_routines(new=True))
            el.addWidget(row(create, None))
            return [empty]
        return [self.routine_row(k, r) for k, r in enumerate(self.rtm_items)]

    def routine_row(self, k, r):
        box = Box(bg=SURFACE, border=BORDER, radius=12); rl = hlay(box, (12, 8, 6, 8), 8)
        rl.addWidget(Icon("event_repeat", 20, ACCENT), 0, Qt.AlignTop)
        col = QWidget(); cl = vlay(col, (0, 0, 0, 0), 1)
        cl.addWidget(ElideLabel(r.get("nom") or "Sans nom", 14, TEXT, 600))
        phrases = r.get("phrases") or []
        if phrases: cl.addWidget(ElideLabel(f"« {phrases[0]} »", 12, TEXT_2))
        labels = [(p.get("titre") or "").strip() or routines_mod.TYPES.get(p.get("type"), ("?", []))[0]
                  if p.get("type") == "actu" else routines_mod.TYPES.get(p.get("type"), ("?", []))[0] for p in r.get("parties", [])]
        n = len(labels)
        cl.addWidget(ElideLabel(f"{n} partie{'s' if n > 1 else ''} : " + ", ".join(labels), 12, TEXT_2, max_lines=2))
        rl.addWidget(col, 1)
        go = IconButton("play_arrow", 20, ACCENT, 34, "Lancer cette routine")
        ed = IconButton("edit_outlined", 18, TEXT_2, 34, "Modifier cette routine")
        go.clicked.connect(lambda k=k: self.launch_routine(k)); ed.clicked.connect(lambda k=k: self.open_routines(sel=k))
        rl.addWidget(go, 0, Qt.AlignTop); rl.addWidget(ed, 0, Qt.AlignTop)
        return box

    def fit_routines_menu(self):
        inner_w = self.REM_W - 32 - 10
        content = 0
        for i in range(self.rtm_lay.count() - 1):
            wdg = self.rtm_lay.itemAt(i).widget()
            if wdg is None: continue
            if wdg.layout() is not None: wdg.layout().activate()
            h = wdg.heightForWidth(inner_w)
            content += (h if h > 0 else wdg.sizeHint().height()) + 8
        scroll_h = max(40, min(420, content + 2))
        self.rtm_scroll.setFixedHeight(scroll_h)
        foot = 10 + 36 if self.rtm_foot.isVisibleTo(self.rtm_panel) else 0
        self.rtm_panel.setFixedHeight(14 + 32 + 10 + scroll_h + foot + 14)
        self.position_routines_menu()

    def position_routines_menu(self):
        """Le menu s'ouvre juste sous la pastille « Routines », sans dépasser de la fenêtre."""
        top = self.rtm_pill.mapTo(self.root, QPoint(0, self.rtm_pill.height() + 6))
        x = max(8, min(top.x(), self.root.width() - self.REM_W - 8))
        self.rtm_panel.move(x, top.y())

    def toggle_routines_menu(self):
        if self.rtm_panel.isVisible(): self.close_routines_menu()
        else: self.open_routines_menu()

    def open_routines_menu(self):
        self.close_reminders()
        self.refresh_routines_summary()                    # relit les routines (elles ont pu changer)
        self.rtm_overlay.setGeometry(self.root.rect()); self.rtm_overlay.show(); self.rtm_overlay.raise_()
        self.build_routines_menu()
        self.rtm_panel.show(); self.rtm_panel.raise_(); self.position_routines_menu()

    def close_routines_menu(self):
        self.rtm_overlay.hide(); self.rtm_panel.hide()

    def launch_routine(self, k):
        """Lance une routine du menu ou des réglages : comme si sa 1re phrase avait été écrite."""
        self.close_routines_menu(); self.close_settings()
        if not (0 <= k < len(self.rtm_items)) or not self.rtm_items[k].get("phrases"): return
        if not self.assistant: self.flash_hint("Athena est arrêtée : clique sur « Relancer »."); return
        phrase = self.rtm_items[k]["phrases"][0]
        threading.Thread(target=self.assistant.process_text, args=(phrase[0].upper() + phrase[1:],), daemon=True).start()

    def open_routines(self, sel=0, new=False):
        items, _custom = engine.routines_for_editor()
        self.rt_items = copy.deepcopy(items)                # copie de travail : rien n'est écrit avant « Enregistrer »
        self.rt_sel = sel if 0 <= sel < len(self.rt_items) else 0
        if new and len(self.rt_items) < routines_mod.MAX_ROUTINES:
            self.rt_items.append(routines_mod.new_routine(self.rt_items)); self.rt_sel = len(self.rt_items) - 1
        self.close_routines_menu()                          # les réglages restent ouverts dessous : on y revient en fermant
        self.size_routines_box()
        self.rt_error.setVisible(False)
        self.render_routine_tabs(); self.render_routine()
        self.rt_modal.setGeometry(self.root.rect()); self.rt_modal.show(); self.rt_modal.raise_()

    def close_routines(self):
        self.rt_modal.hide()

    @staticmethod
    def _clear(lay):
        while lay.count():
            it = lay.takeAt(0)
            w = it.widget()
            if w is not None: w.hide(); w.setParent(None); w.deleteLater()

    def render_routine_tabs(self):
        self._clear(self.rt_tabs_lay)
        for i, r in enumerate(self.rt_items):
            on = i == self.rt_sel
            chip = Clickable(bg=ACCENT if on else SURFACE, border=None if on else BORDER, radius=17); chip.setFixedHeight(34)
            hlay(chip, (14, 0, 14, 0)).addWidget(Text(r.get("nom") or "Sans nom", 14, ON_ACCENT if on else TEXT, 600 if on else 500))
            chip.clicked.connect(lambda i=i: self.select_routine(i))
            self.rt_tabs_lay.addWidget(chip)
        if len(self.rt_items) < routines_mod.MAX_ROUTINES:
            add = Clickable(border=BORDER, radius=17); add.setFixedHeight(34); add.setToolTip("Créer une nouvelle routine")
            al = hlay(add, (10, 0, 14, 0), 4); al.addWidget(Icon("add", 18, TEXT_2)); al.addWidget(Text("Nouvelle", 14, TEXT_2, 500))
            add.clicked.connect(self.add_routine)
            self.rt_tabs_lay.addWidget(add)
        self.rt_delete.setVisible(bool(self.rt_items))
        self.rt_tabs.updateGeometry()

    def select_routine(self, i):
        self.rt_sel = i; self.render_routine_tabs(); self.render_routine()

    def add_routine(self):
        if len(self.rt_items) >= routines_mod.MAX_ROUTINES: return
        self.rt_items.append(routines_mod.new_routine(self.rt_items))
        self.select_routine(len(self.rt_items) - 1)

    def delete_routine(self):
        if not self.rt_items: return
        del self.rt_items[self.rt_sel]
        self.select_routine(max(0, self.rt_sel - 1))

    def _field_label(self, text):
        return Text(text, 12, TEXT_2)

    def render_routine(self):
        """Dessine la routine choisie (nom, phrases, parties). Redessiné seulement quand la liste des parties change (pas à chaque lettre tapée)."""
        self._clear(self.rt_lay)
        if not self.rt_items:
            self.rt_lay.addWidget(Text("Aucune routine. Clique sur « Nouvelle » pour en créer une, "
                                       "ou sur « Enregistrer » pour garder Athena sans routine.", 14, TEXT_2, wrap=True))
            self.rt_lay.addStretch(1); return
        r = self.rt_items[self.rt_sel]
        name = QLineEdit(r.get("nom", "")); name.setMaxLength(40); name.setStyleSheet(self._input_css()); name.setPlaceholderText("Routine du soir")
        def set_name(s, r=r):
            r["nom"] = s; self.render_routine_tabs()
        name.textEdited.connect(set_name)
        self.rt_lay.addWidget(self._field_label("Nom")); self.rt_lay.addWidget(name)
        phrases = QLineEdit(", ".join(r.get("phrases", []))); phrases.setMaxLength(400); phrases.setStyleSheet(self._input_css())
        phrases.setPlaceholderText("routine du soir, bonne nuit athena")
        phrases.textEdited.connect(lambda s, r=r: r.__setitem__("phrases", [p.strip() for p in s.split(",") if p.strip()]))
        self.rt_lay.addWidget(self._field_label("Phrases pour la lancer (séparées par des virgules, au moins 2 mots chacune)"))
        self.rt_lay.addWidget(phrases)
        parts = r.setdefault("parties", [])
        self.rt_lay.addWidget(Text(f"PARTIES ({len(parts)}/{routines_mod.MAX_PARTS})", 13, TEXT_2, 600))
        for i, part in enumerate(parts):
            self.rt_lay.addWidget(self._part_card(parts, i, part))
        if len(parts) < routines_mod.MAX_PARTS:
            dd = NoWheelCombo(); dd.setStyleSheet(self._combo_css("7px 10px")); dd.setFont(make_font(14))
            for k, (label, _f) in routines_mod.TYPES.items(): dd.addItem(label, k)
            add = Clickable(border="#5A5F67", radius=18); add.setFixedHeight(36)
            al = hlay(add, (10, 0, 16, 0), 4); al.addWidget(Icon("add", 18, TEXT)); al.addWidget(Text("Ajouter la partie", 14, TEXT, 600))
            def do_add(dd=dd, parts=parts):
                parts.append(routines_mod.new_part(dd.currentData())); self.render_routine()
                QTimer.singleShot(50, lambda: self.rt_scroll.verticalScrollBar().setValue(self.rt_scroll.verticalScrollBar().maximum()))
            add.clicked.connect(do_add)
            self.rt_lay.addWidget(row(dd, add, None, spacing=8))
        self.rt_lay.addStretch(1)

    def _part_card(self, parts, i, part):
        k = part.get("type")
        label, fields = routines_mod.TYPES.get(k, ("?", []))
        card = Box(bg=SURFACE, border=BORDER, radius=12); cl = vlay(card, (14, 10, 10, 12), 6)
        top = QWidget(); tl = hlay(top, (0, 0, 0, 0), 8)
        tl.addWidget(Text(f"{i + 1}.", 14, TEXT_2, 600)); tl.addWidget(Icon(routines_mod.ICONS.get(k, "chat"), 20, ACCENT))
        tl.addWidget(Text(label, 15, TEXT, 600)); tl.addStretch(1)
        def move(d, i=i):
            j = i + d
            if 0 <= j < len(parts): parts[i], parts[j] = parts[j], parts[i]; self.render_routine()
        def remove(i=i):
            del parts[i]; self.render_routine()
        for icon, tip, fn, ok in (("arrow_upward", "Monter", lambda: move(-1), i > 0), ("arrow_downward", "Descendre", lambda: move(1), i < len(parts) - 1),
                                  ("delete_outline", "Retirer cette partie", remove, True)):
            b = IconButton(icon, 18, TEXT_2 if ok else BORDER, 32, tip if ok else "")
            if ok: b.clicked.connect(fn)
            tl.addWidget(b)
        cl.addWidget(top)
        if self.RT_HELP.get(k): cl.addWidget(Text(self.RT_HELP[k], 12, TEXT_2, wrap=True))
        edits = {}
        for key, flabel, limit, _req, choices in fields:
            if choices:
                dd = NoWheelCombo(); dd.setStyleSheet(self._combo_css("6px 10px")); dd.setFont(make_font(14))
                for v, lab in choices:
                    if key == "longueur" and v == "normale":          # le nombre vient de config.toml
                        n = engine.ROUTINE_NEWS_SENTENCES; lab = f"Normale ({n} phrase{'s' if n > 1 else ''})"
                    dd.addItem(lab, v)
                dd.setCurrentIndex(max(0, dd.findData(part.get(key))))
                dd.currentIndexChanged.connect(lambda _n, dd=dd, key=key: part.__setitem__(key, dd.currentData()))
                cl.addWidget(row(self._field_label(flabel), dd, None, spacing=10))
            else:
                le = QLineEdit(part.get(key, "")); le.setMaxLength(limit); le.setStyleSheet(self._input_css()); le.setPlaceholderText(self.RT_EXAMPLE.get(key, ""))
                le.textEdited.connect(lambda s, key=key: part.__setitem__(key, s))
                cl.addWidget(self._field_label(flabel)); cl.addWidget(le)
                edits[key] = le
        if k == "actu":
            self._actu_examples(parts, i, part, edits)
        return card

    def _actu_examples(self, parts, i, part, edits):
        """Exemples des champs vides d'une actualité : un thème différent pour chaque
        actualité, puis des sites qui suivent le titre ou la recherche tapés."""
        rank = sum(1 for p in parts[:i] if p.get("type") == "actu")
        start = routines_mod.actu_examples("", "", rank)

        def update(_s=""):
            title, query, sites = routines_mod.actu_examples(part.get("titre", ""), part.get("recherche", ""), rank)
            if "sites" in edits and sites:
                edits["sites"].setPlaceholderText(f"ex. : {sites}")

        for key, val in (("titre", start[0]), ("recherche", start[1])):
            if key in edits and val:
                edits[key].setPlaceholderText(f"ex. : {val}")
        for key in ("titre", "recherche"):
            if key in edits:
                edits[key].textEdited.connect(update)
        update()

    def save_routines(self, run):
        errors = engine.save_routines(self.rt_items)
        if errors:
            more = f"\n… et {len(errors) - 4} autre(s) problème(s)." if len(errors) > 4 else ""
            self.rt_error.setText("Pas enregistré :\n• " + "\n• ".join(errors[:4]) + more); self.rt_error.setVisible(True)
            return False
        current = self.rt_items[self.rt_sel] if self.rt_items else None
        self.rt_modal.hide(); self.refresh_routines_summary()
        if run: self.close_settings()
        if run and current:
            phrase = current["phrases"][0]
            if self.assistant:
                threading.Thread(target=self.assistant.process_text, args=(phrase[0].upper() + phrase[1:],), daemon=True).start()
            else:
                self.flash_hint("Routines enregistrées. Athena est arrêtée : clique sur « Relancer ».")
        else:
            self.flash_hint("Routines enregistrées." if self.rt_items else "Plus aucune routine : la pastille « Routines » permet d'en créer une.")
        return True

    # ================================================================== mises à jour de l'affichage
    def refresh_mic(self):
        if self.mic_on: self.mic_btn.set("mic", ACCENT, ON_ACCENT)
        else: self.mic_btn.set("mic_off", SURFACE_2, ICON_GREY)
        self.mic_btn.setToolTip("Micro allumé : cliquer pour l'éteindre" if self.mic_on else "Micro éteint : cliquer pour l'allumer")

    def refresh_send(self):
        has = bool(self.text_input.text().strip())
        self.send_btn.set("arrow_upward", ACCENT if has else SURFACE_2, ON_ACCENT if has else TEXT_2)

    def refresh_hint(self):
        if self.mic_on:
            self.hint.setText("Micro allumé · Athena t'écoute et te répond à voix haute" if self.assistant
                              else "Micro allumé · Athena est arrêtée : clique sur « Relancer »")
        else:
            self.hint.setText("Micro éteint · mode écrit")

    @staticmethod
    def pdf_info_ok(info):
        if info is None: return True
        if not isinstance(info, dict): return False
        if "error" in info: return isinstance(info["error"], str)
        return isinstance(info.get("name"), str) and isinstance(info.get("pages"), int)

    def refresh_pdf(self, info):
        if info and "name" in info:
            self.doc_state["name"] = info["name"]
            self.pdf_name.setText(info["name"][:80])
            n = info["pages"]
            one, many = info.get("unit"), info.get("unit_plural")
            one, many = (one, many) if isinstance(one, str) and isinstance(many, str) and one.isalpha() and many.isalpha() else ("page", "pages")
            self.pdf_detail.setText(f"{n} {one if n == 1 else many}")
            self.pdf_chip.setVisible(True)
            self.text_input.setPlaceholderText("Pose une question sur le document, ou écris « résume »…")
        else:
            self.doc_state["name"] = None
            self.pdf_chip.setVisible(False)
            self.text_input.setPlaceholderText("Écris ta question…")

    def refresh_welcome(self):
        if self.assistant:
            self.welcome_sub.setText("Dis « Athena » ou écris ta question." if self.mic_on else "Écris ta question.")
        else:
            self.welcome_sub.setText("Athena est arrêtée. Clique sur « Relancer » en haut à droite.")

    def set_status(self, text):
        active = any(k in text for k in ACTIVE_STATUS)
        self.status_dot.set_color(ACCENT if active else DOT_OFF)
        self.status_label.setText(text.replace("...", "…")); self.status_pill.setToolTip(text)
        self.status_label.set_color(TEXT if active else TEXT_2)

    def set_run_button(self, state):
        self.run_btn.setVisible(state == "off")
        self.fit_header()

    def fit_header(self):
        """Fenêtre étroite : les pastilles « Mise à jour », « Routines » et « Rappels » perdent leur mot (icône, compteur et flèche
        restent, le nom est dans l'infobulle) plutôt que de se chevaucher. La pastille d'état, elle, se raccourcit déjà (« … »)."""
        if not hasattr(self, "header") or not hasattr(self, "run_btn"): return       # pas encore construit
        avail = self.brave_state.get("avail") or (self.root.width() - (SIDEBAR_W + 1 if self.sidebar_open else 0))
        for compact in (False, True):
            self.rtm_label.setVisible(not compact); self.rem_label.setVisible(not compact); self.upd_label.setVisible(not compact)
            for pill in (self.rtm_pill, self.rem_pill, self.upd_pill):
                pill.setMinimumWidth(0); pill.layout().activate(); self._fit_width(pill, 14)
            lay = self.header.layout(); lay.invalidate()
            if lay.minimumSize().width() <= avail: break

    def refresh_audio_summary(self):
        self.audio_note.setText("" if self.audio_confirmed else "Pas encore choisi : la fenêtre s'ouvrira au premier allumage du micro.")

    @staticmethod
    def _quota_level(info):
        """(utilisé, plafond, seuil de pause, niveau) ; niveau 0 = normal, 1 = alerte, 2 = en pause. None si les données sont inutilisables."""
        def num(v): return isinstance(v, int) and not isinstance(v, bool) and v >= 0
        if not isinstance(info, dict) or not num(info.get("used")) or not num(info.get("limit")) or not info["limit"]: return None
        used, limit = info["used"], info["limit"]
        warn = info["warn"] if num(info.get("warn")) else int(limit * 0.9)
        block = info["block"] if num(info.get("block")) else 0
        return used, limit, block, 2 if (block and used >= block) else 1 if (warn and used >= warn) else 0

    def refresh_brave(self):
        """Encarts Brave et Tavily : gris en temps normal, orange quand le quota du mois approche (alerte_brave, alerte_tavily), rouges en pause."""
        brave, tavily = self._quota_level(self.brave_state["info"]), self._quota_level(self.brave_state["tavily"])
        want_b = bool(self.show_brave and brave and self.brave_state["info"].get("active", True))   # Brave inutilisé : pas d'encart
        want_t = bool(self.show_tavily and tavily)
        avail = self.brave_state["avail"]
        show_b = want_b and avail >= BRAVE_MIN_WIDTH
        show_t = want_t and avail >= (QUOTA2_MIN_WIDTH if show_b else BRAVE_MIN_WIDTH)
        self.brave_box.setVisible(show_b); self.tavily_box.setVisible(show_t)
        if want_b:
            official = self.brave_state["info"].get("source") == "brave"
            self._fill_quota("Brave", brave, self.brave_box, self.brave_dot, self.brave_count, self.brave_detail,
                "Requêtes comptées par Brave lui-même ce mois-ci, tous usages confondus (avec 5 à 10 minutes de retard)." if official else
                "Recherches faites par Athena avec l'API Brave ce mois-ci (les autres usages de ta clé ne sont pas comptés).")
        if want_t:
            self._fill_quota("Tavily", tavily, self.tavily_box, self.tavily_dot, self.tavily_count, self.tavily_detail,
                "Crédits Tavily utilisés ce cycle, comptés par Tavily lui-même.")
        self.fit_header()

    def _fill_quota(self, name, state, box, dot, count, detail, source):
        used, limit, block, level = state
        color = (None, ACCENT, VEILLE_FIT_COLORS["no"])[level]
        count.setText(f"{used} / {limit}")
        dot.set_color(color or TEXT_2); box.style(border=color or BORDER); box.glow(color)
        detail.setText(f"{name} en pause" if level == 2 else "quota bientôt atteint" if level == 1 else "Crédits utilisés")
        self._fit_width(box)       # jamais rogné : c'est la pastille d'état qui se raccourcit
        box.setToolTip((f"Quota presque atteint : {name} est en pause, les recherches continuent avec les autres moteurs. " if level == 2 else
                        ("Quota bientôt atteint. " if level == 1 else "") + (f"{name} sera mis en pause à {block}. " if block else "")) + source + " Masquable dans ⚙.")

    def flash_hint(self, msg):
        """Message temporaire (orange) dans la ligne d'aide, 2,5 s ; un nouveau message relance le délai (l'ancien ne l'efface plus trop tôt)."""
        self.hint.setText(msg); self.hint.set_color(ACCENT)
        if getattr(self, "_hint_timer", None) is None:
            self._hint_timer = QTimer(self); self._hint_timer.setSingleShot(True)
            self._hint_timer.timeout.connect(lambda: (self.hint.set_color(TEXT_2), self.refresh_hint()))
        self._hint_timer.start(2500)

    # ================================================================== éléments de la conversation
    def show_chat(self): self.stack.setCurrentIndex(1)

    def new_turn(self, first=None):
        t = QWidget(); t.lay = vlay(t, (0, 0, 0, 0), 16)
        if first is not None: t.lay.addWidget(first)
        self.add_to_chat(t)
        return t

    def add_to_chat(self, widget):
        self.chat_lay.insertWidget(self.chat_lay.count() - 1, widget)
        self.scroll_to_end()

    def scroll_to_end(self):
        """Descend tout en bas, cartes Sources comprises : leur hauteur n'est connue qu'après l'affichage, donc on recommence un peu plus tard."""
        def go():
            bar = self.chat_scroll.verticalScrollBar(); bar.setValue(bar.maximum())
        for delay in (0, 80, 300): QTimer.singleShot(delay, go)

    def question_text(self, text):
        return Text(text, 20, TEXT, 600, sel=True, wrap=True)

    def source_card(self, number, src):
        url = src["url"]
        domain = urlparse(url).netloc.removeprefix("www.") or url
        card = Clickable(bg=SURFACE, border=BORDER, radius=12); card.setFixedWidth(224); card.setToolTip(url)
        cl = vlay(card, (14, 12, 14, 12), 8)
        cl.addWidget(row(Badge(str(number)), ElideLabel(domain, 12, TEXT_2), spacing=8))
        cl.addWidget(ElideLabel(src.get("title") or domain, 14, TEXT, 500, max_lines=2))
        card.clicked.connect(lambda u=url: open_url(u))
        read = Clickable(radius=10); read.setToolTip("Athena lit la page et la résume")
        hlay(read, (10, 6, 10, 6), 6)
        read.layout().addWidget(Icon("auto_stories", 16, ACCENT)); read.layout().addWidget(Text("Lire", 13, TEXT_2, 500))
        read.clicked.connect(lambda u=url: self.read_page(u))
        via = str(src.get("via") or "").strip()
        foot = row(read, ElideLabel(f"via {via}", 12, TEXT_2), spacing=6) if via else row(read, None)
        if via: foot.findChild(ElideLabel).setToolTip(f"Trouvé par : {via}")
        foot.setFixedWidth(224)
        return column(card, foot, spacing=2)

    def read_page(self, url):
        if self.assistant:
            threading.Thread(target=self.assistant.process_text, args=(f"Lis et résume cette page : {url}",), daemon=True).start()

    def offer_card(self, number, src):
        url = src["url"]
        card = Box(bg=SURFACE, border=BORDER, radius=12); card.setToolTip(url)
        cl = vlay(card, (16, 14, 16, 14), 8)
        cl.addWidget(row(Badge(str(number), 22, 11), ElideLabel(src.get("title") or url, 16, TEXT, 600, max_lines=2), spacing=10))
        if src.get("subtitle"):
            cl.addWidget(row(Icon("place_outlined", 15, ACCENT), ElideLabel(src["subtitle"], 13, TEXT_2), spacing=6))
        if src.get("snippet"): cl.addWidget(ElideLabel(src["snippet"], 14, ANSWER, max_lines=3))
        b_open, b_read = pill_button("open_in_new", "Ouvrir", True), pill_button("auto_stories", "Lire")
        b_open.clicked.connect(lambda u=url: open_url(u)); b_read.clicked.connect(lambda u=url: self.read_page(u))
        via = str(src.get("via") or "").strip()                      # « via Jooble » (offres de l'API) ; rien pour la recherche web
        if via:
            lab = ElideLabel(f"via {via}", 12, TEXT_2); lab.setToolTip(f"Offre trouvée par : {via}")
            cl.addWidget(row(b_open, b_read, lab, None, spacing=8))
        else: cl.addWidget(row(b_open, b_read, None, spacing=8))
        return card

    def sources_block(self, sources):
        w = QWidget(); l = vlay(w, (0, 0, 0, 0), 10)
        if sources and all(s.get("kind") == "offre" for s in sources):
            l.addWidget(Text("OFFRES", 13, TEXT_2, 600))
            col = QWidget(); cl = vlay(col, (0, 0, 0, 0), 10)
            for i, s in enumerate(sources, 1): cl.addWidget(self.offer_card(i, s))
            l.addWidget(col)
        else:
            l.addWidget(Text("SOURCES", 13, TEXT_2, 600))
            flow = QWidget(); fl = FlowLayout(12); flow.setLayout(fl); fl.setContentsMargins(0, 0, 0, 0)
            for i, s in enumerate(sources, 1): fl.addWidget(self.source_card(i, s))
            l.addWidget(flow)
        return w

    def action_button(self, icon_widget, label, tip, handler):
        b = Clickable(bg=SURFACE, border=BORDER, radius=12); b.setToolTip(tip)
        hlay(b, (14, 9, 14, 9), 10)
        b.layout().addWidget(icon_widget); b.layout().addWidget(Text(label, 14, TEXT, 500))
        b.clicked.connect(handler)
        return row(b, None)

    def mail_buttons(self):
        """Un bouton par cible du réglage « messagerie » (logiciel, ou adresse web de chaque boîte). Aucun s'il n'y a rien à ouvrir."""
        buttons = []
        for target in engine.mail_targets():
            def open_mail(t=target):
                def work():
                    try: engine.open_mail_target(t)
                    except engine.MailError as ex: self.ui_queue.put(("hint", str(ex)))
                threading.Thread(target=work, daemon=True).start()
            icon_file = engine.mail_icon_path(target["exe"]) if target["kind"] == "app" else ""
            if icon_file and os.path.isfile(icon_file):
                icon = QLabel(); icon.setFixedSize(22, 22); icon.setScaledContents(True); icon.setPixmap(QPixmap(icon_file))
            else:
                icon = Icon("open_in_new" if target["kind"] == "web" else "mail_outline", 20, ACCENT)
            tip = (f"Ouvrir {target['name']} dans ton navigateur" if target["kind"] == "web" else f"Ouvrir {target['name']} sur ta boîte de réception")
            buttons.append(self.action_button(icon, f"Ouvrir {target['name']}", tip, open_mail))
        return buttons

    def agenda_connect_button(self):
        def open_tab():
            self.open_settings("services")
            QTimer.singleShot(0, lambda: self.st_pages["services"].ensureWidgetVisible(self.ag_connect, 0, 120))
        return self.action_button(Icon("event_repeat", 20, ACCENT), "Renouveler l'accès à l'agenda",
                                  "Ouvre Réglages > Clés et services > Agenda Google pour te reconnecter", open_tab)

    def capsule(self, index, title=None):
        """Capsule (une par jour, par boîte mail, par rubrique) : deux gris très proches, un sur deux."""
        c = Box(bg=AGENDA_BG[index % 2], radius=16); cl = vlay(c, (16, 12, 16, 12), 9)
        if title: cl.addWidget(Text(title, 15, TEXT, 600))
        return c, cl

    def veille_cards(self, data):
        out = QWidget(); ol = vlay(out, (0, 0, 0, 0), 10)

        def new_tag():
            t = Box(bg=ACCENT, radius=8); hlay(t, (7, 1, 7, 1)).addWidget(Text("NOUVEAU", 10, ON_ACCENT, 700)); return t

        def buttons(url):
            a, b = pill_button("open_in_new", "Ouvrir", True, pad=(12, 6)), pill_button("auto_stories", "Lire", pad=(12, 6))
            a.clicked.connect(lambda u=url: open_url(u)); b.clicked.connect(lambda u=url: self.read_page(u))
            return row(a, b, None, spacing=8)

        def wrapped_row(items):
            w = QWidget(); fl = FlowLayout(8); w.setLayout(fl); fl.setContentsMargins(0, 0, 0, 0)
            for it in items: fl.addWidget(it)
            return w

        def model_row(m):
            color = VEILLE_FIT_COLORS.get(m["fit"], DOT_OFF)
            size = "taille inconnue" if m["size_gb"] is None else f"{'≈ ' if m['estimated'] else ''}{m['size_gb']:.1f} Go"
            head = [Text(m["name"], 15, TEXT, 600, sel=True)]
            if m["star"]: head.insert(0, Icon("star", 16, ACCENT))
            if m["new"]: head.append(new_tag())
            meta = [Dot(9, color), Text(f"{VEILLE_FIT_LABELS.get(m['fit'], '')} · {size}", 12, color, 600)]
            extra = " · ".join(x for x in (", ".join(m["caps"]), m["by"], m["date"]) if x)
            meta.append(Text(extra, 12, TEXT_2))
            w = QWidget(); l = vlay(w, (0, 0, 0, 0), 5)
            l.addWidget(wrapped_row(head)); l.addWidget(wrapped_row(meta))
            if m.get("desc"): l.addWidget(ElideLabel(m["desc"], 13, ANSWER, max_lines=2))
            if m.get("pull"): l.addWidget(Text(m["pull"], 12, TEXT_2, sel=True, wrap=True, family="Consolas"))
            l.addWidget(buttons(m["url"]))
            return w

        def article_row(a):
            head = [Text(a["title"], 15, TEXT, 600, sel=True)]
            if a["new"]: head.append(new_tag())
            w = QWidget(); l = vlay(w, (0, 0, 0, 0), 5)
            l.addWidget(wrapped_row(head)); l.addWidget(Text(" · ".join(x for x in (a["source"], a["date"]) if x), 12, TEXT_2))
            l.addWidget(buttons(a["url"]))
            return w

        if data.get("recap"):
            ol.addWidget(Text("Rien de nouveau depuis tes dernières news IA. Derniers éléments connus :", 14, TEXT_2, wrap=True))
        for i, (title, rows) in enumerate((("Modèles", [model_row(m) for m in data.get("models") or []]),
                                           ("Articles (en français)", [article_row(a) for a in data.get("articles") or []]))):
            if rows:
                c, cl = self.capsule(i, title); cl.setSpacing(14)
                for r_ in rows: cl.addWidget(r_)
                ol.addWidget(c)
        notes = []
        if data.get("hidden_big"):
            notes.append(f"{data['hidden_big']} modèle(s) trop gros pour ta carte (plus de {veille.SIZE_LIMIT_GB:g} Go) non affichés.")
        notes += [f"⚠ Source indisponible — {e}" for e in data.get("errors") or []]
        for n in notes: ol.addWidget(Text(n, 13, TEXT_2, sel=True, wrap=True))
        return out

    def mail_cards(self, data):
        out = QWidget(); ol = vlay(out, (0, 0, 0, 0), 10)
        for i, box in enumerate(data["boxes"]):
            color = MAIL_COLORS[i % len(MAIL_COLORS)]
            n, shown = box["total"], len(box["mails"])
            count = f"{n} non lu{'s' if n > 1 else ''}" + (f" (les {shown} plus récents)" if data.get("listing") and shown < n else "")
            c, cl = self.capsule(i); cl.setSpacing(10)
            cl.addWidget(row(Dot(9, color), Text(box["name"], 15, TEXT, 600), Text(count, 13, TEXT_2), spacing=10))
            for m in box["mails"]:
                sender = "  ·  ".join(x for x in (m["name"], m["addr"]) if x)
                when = Text(m["when"], 13, color, 600, wrap=True); when.setFixedWidth(86)
                mw = QWidget(); ml = vlay(mw, (0, 0, 0, 0), 2)
                ml.addWidget(row(when, Text(m["subject"], 15, ANSWER, sel=True, wrap=True), spacing=8, align=Qt.AlignTop))
                if sender: ml.addWidget(row(94, Text(sender, 12, TEXT_2, sel=True, wrap=True), spacing=0))
                cl.addWidget(mw)
            ol.addWidget(c)
        for line in data.get("errors") or []: ol.addWidget(Text(line, 14, TEXT_2, sel=True, wrap=True))
        return out

    @staticmethod
    def weather_look(code):
        """Icône et couleur selon le code météo officiel (WMO) d'Open-Meteo."""
        if not isinstance(code, int): return "device_thermostat", TEXT_2
        if code in (0, 1): return "wb_sunny", WEATHER_SUN
        if code == 2: return "wb_cloudy", "#D9C48A"
        if code == 3: return "cloud", WEATHER_GREY
        if code in (45, 48): return "foggy", WEATHER_GREY
        if 51 <= code <= 57: return "grain", "#7DB4E6"
        if 61 <= code <= 67 or 80 <= code <= 82: return "beach_access", WEATHER_RAIN
        if 71 <= code <= 77 or code in (85, 86): return "ac_unit", "#CFE3F5"
        if code >= 95: return "thunderstorm", "#B39DDB"
        return "device_thermostat", TEXT_2

    def weather_card(self, data):
        """Carte météo : une journée (grande icône, températures, pastilles pluie / vent / soleil) ou plusieurs (une ligne par jour)."""
        deg = lambda x: "?" if x is None else f"{round(x)}°"
        dec = lambda x: f"{x:.1f}".replace(".", ",")
        where = data.get("place") or ""
        if data.get("region"): where += f", {data['region']}"
        out = Box(bg=AGENDA_BG[0], radius=16); ol = vlay(out, (20, 16, 20, 12), 12)
        days = data["days"]

        def chip(icon, color, label):
            c = Box(bg=AGENDA_BG[1], radius=10); cl = hlay(c, (10, 6, 12, 6), 6)
            cl.addWidget(Icon(icon, 16, color)); cl.addWidget(Text(label, 13, TEXT)); return c

        if len(days) == 1 and not data.get("span"):
            d, now = days[0], data.get("now")
            icon, color = self.weather_look(d["code"])
            mid = QWidget(); ml = vlay(mid, (0, 0, 0, 0), 2)
            desc = d.get("desc") or ""
            ml.addWidget(Text(desc[:1].upper() + desc[1:], 20, TEXT, 600, wrap=True))
            ml.addWidget(Text("  ·  ".join(x for x in (where, d.get("label")) if x), 13, TEXT_2, wrap=True))
            mid._expand = True
            right = QWidget(); rl = vlay(right, (0, 0, 0, 0), 0)
            if now and now.get("temp") is not None:
                rl.addWidget(Text(deg(now["temp"]), 32, TEXT, 600, align=Qt.AlignRight))
                small = (f"ressenti {deg(now['feels'])}  ·  " if now.get("feels") is not None else "") + f"{deg(d['tmin'])} / {deg(d['tmax'])}"
            else:
                rl.addWidget(Text(f"{deg(d['tmin'])} / {deg(d['tmax'])}", 30, TEXT, 600, align=Qt.AlignRight))
                small = "min / max"
            rl.addWidget(Text(small, 12, TEXT_2, align=Qt.AlignRight))
            ol.addWidget(row(Icon(icon, 56, color), mid, right, spacing=16))
            chips = []
            mm, prob = d.get("mm"), d.get("prob")
            if (mm or 0) >= 0.5 or (prob or 0) >= 20:
                chips.append(chip("water_drop", WEATHER_RAIN, "  ·  ".join(x for x in ((f"{dec(mm)} mm" if mm is not None else ""),
                                                                                   (f"{round(prob)} %" if prob is not None else "")) if x)))
            elif mm is not None or prob is not None:
                chips.append(chip("water_drop", TEXT_2, "Pas de pluie"))
            if d.get("wind") is not None:
                chips.append(chip("air", ICON_GREY, f"{round(d['wind'])} km/h" + (f"  ·  rafales {round(d['gusts'])}" if d.get("gusts") is not None else "")))
            if d.get("sunrise") and d.get("sunset"):
                chips.append(chip("wb_twilight", WEATHER_SUN, f"{d['sunrise']}  →  {d['sunset']}"))
            if chips:
                fw = QWidget(); fl = FlowLayout(8); fw.setLayout(fl); fl.setContentsMargins(0, 0, 0, 0)
                for c in chips: fl.addWidget(c)
                ol.addWidget(fw)
        else:
            ol.addWidget(Text("  ·  ".join(x for x in (where, data.get("span")) if x), 15, TEXT, 600, wrap=True))
            for d in days:
                icon, color = self.weather_look(d["code"])
                label = Text(d.get("label") or "", 14, TEXT, 600); label.setFixedWidth(150)
                desc = Text(d.get("desc") or "", 14, ANSWER, wrap=True); desc._expand = True
                items = [label, Icon(icon, 24, color), desc]
                if (d.get("mm") or 0) >= 0.5 or (d.get("prob") or 0) >= 50:
                    items += [Icon("water_drop", 14, WEATHER_RAIN), Text(f"{round(d['prob'] or 0)} %", 13, WEATHER_RAIN)]
                temps = Text(f"{deg(d['tmin'])} / {deg(d['tmax'])}", 14, TEXT, 600, align=Qt.AlignRight); temps.setFixedWidth(84)
                ol.addWidget(row(*items, temps, spacing=10))
        ol.addWidget(Text("Source : Open-Meteo.com", 11, TEXT_2, align=Qt.AlignRight))
        return out

    def agenda_cards(self, data):
        out = QWidget(); ol = vlay(out, (0, 0, 0, 0), 10)

        def event_row(ev, show_cal):
            color = AGENDA_MINE if ev["mine"] else AGENDA_SHARED
            detail = [x for x in (ev["location"], ev["calendar"] if show_cal else "") if x]
            when = Text(ev["when"], 14, color, 600, wrap=True); when.setFixedWidth(118)
            col = QWidget(); cl = vlay(col, (0, 0, 0, 0), 2)
            cl.addWidget(row(when, Text(ev["title"], 15, ANSWER, sel=True, wrap=True), spacing=8, align=Qt.AlignTop))
            if detail: cl.addWidget(Text("  ·  ".join(detail), 12, TEXT_2, sel=True, wrap=True))
            d = Dot(9, color)
            dot_wrap = QWidget(); dw = vlay(dot_wrap, (0, 6, 0, 0)); dw.addWidget(d); dw.addStretch(1); dot_wrap.setFixedWidth(9)
            col._expand = True
            return row(dot_wrap, col, spacing=10, align=Qt.AlignTop)

        for i, day in enumerate(data["days"]):
            c, cl = self.capsule(i, day["title"])
            for ev in day["events"]: cl.addWidget(event_row(ev, data["show_calendar"]))
            ol.addWidget(c)
        for line in [data.get("empty"), data.get("more"), data.get("count")] + list(data.get("errors") or []):
            if line: ol.addWidget(Text(line, 14, TEXT_2, sel=True, wrap=True))
        if data.get("mixed"):
            ol.addWidget(row(Dot(9, AGENDA_MINE), Text("Mes agendas", 12, TEXT_2), Dot(9, AGENDA_SHARED), Text("Partagés avec moi", 12, TEXT_2), None, spacing=8))
        return out

    def ai_block(self, text, sources=None, actions=None, agenda=None, mails=None, veille_data=None, note=None, weather=None):
        w = QWidget(); l = vlay(w, (0, 0, 0, 0), 14)
        l.addWidget(row(Dot(10, ACCENT), Text("Athena", 14, TEXT, 600), None, spacing=8))
        body = QWidget(); bl = vlay(body, (0, 0, 0, 0), 12)
        if weather:                                    # carte météo : titre de la routine éventuel, réponse « Oui / Non » éventuelle, puis la carte
            head = text.partition("\n\n")[0] if "\n\n" in text else ""
            for line in (head, weather.get("lead")):
                if line: bl.addWidget(Text(line, 17, ANSWER, sel=True, wrap=True))
            bl.addWidget(self.weather_card(weather))
        elif agenda:
            bl.addWidget(Text(text.partition("\n\n")[0], 17, ANSWER, sel=True, wrap=True)); bl.addWidget(self.agenda_cards(agenda))
        elif mails:
            bl.addWidget(Text(text, 17, ANSWER, sel=True, wrap=True)); bl.addWidget(self.mail_cards(mails))
        elif veille_data:
            bl.addWidget(Text(text.partition("\n\n")[0], 17, ANSWER, sel=True, wrap=True)); bl.addWidget(self.veille_cards(veille_data))
        else:
            bl.addWidget(Text(text, 17, ANSWER, sel=True, wrap=True))
        l.addWidget(body)
        # bouton « Copier »
        copy = Clickable(radius=10); hlay(copy, (10, 10, 10, 10), 8)
        c_icon, c_label = Icon("content_copy", 18, TEXT_2), Text("Copier", 14, TEXT_2)
        copy.layout().addWidget(c_icon); copy.layout().addWidget(c_label)
        def do_copy():
            QApplication.clipboard().setText(text)
            c_icon.set_icon("check"); c_label.setText("Copié")
            QTimer.singleShot(1500, lambda: (c_icon.set_icon("content_copy"), c_label.setText("Copier")))
        copy.clicked.connect(do_copy)
        l.addWidget(row(copy, None))
        if note in NOTE_TEXTS:
            l.insertWidget(2, row(Icon("info_outline", 15, TEXT_2), Text(NOTE_TEXTS[note], 12, TEXT_2, wrap=True), spacing=6))
        if {"mail", "thunderbird"} & set(actions or []):          # « thunderbird » : ancien nom, dans les discussions déjà enregistrées
            for b in self.mail_buttons(): l.addWidget(b)
        if "agenda_connect" in (actions or []): l.addWidget(self.agenda_connect_button())
        if sources: l.addWidget(self.sources_block(sources))
        return w

    def system_note(self, text):
        return Text(text, 13, TEXT_2, align=Qt.AlignCenter)

    def show_pending(self, label):
        if self.pending is None:
            self.pending_label = Text(label, 15, TEXT_2)
            self.pending = row(Spinner(16, 2, ACCENT), self.pending_label, None, spacing=12)
            self.current_turn.lay.addWidget(self.pending)
            self.scroll_to_end()
        else:
            self.pending_label.setText(label)

    def hide_pending(self):
        if self.pending is not None:
            self.pending.setParent(None); self.pending.deleteLater()
        self.pending = self.pending_label = None

    # ================================================================== barre latérale : historique des discussions
    @staticmethod
    def when(ts):
        d, today = datetime.datetime.fromtimestamp(ts), datetime.date.today()
        days = (today - d.date()).days
        if days <= 0: return f"Aujourd'hui {d:%H:%M}"
        return "Hier" if days == 1 else f"Il y a {days} jours"

    def is_busy(self): return self.current_turn is not None or self.pending is not None

    def refresh_sidebar(self):
        while self.side_lay.count() > 1:
            wdg = self.side_lay.takeAt(0).widget()
            if wdg: wdg.setParent(None); wdg.deleteLater()
        items = self.store.items(keep=self.conv_id)

        def add(w): self.side_lay.insertWidget(self.side_lay.count() - 1, w)

        def section(label, group):
            if not group: return
            add(Text(label, 12, TEXT_2, 600))
            for it in group: add(self.conv_row(it))

        section("ÉPINGLÉES", [it for it in items if it["pinned"]])
        section("RÉCENTES", [it for it in items if not it["pinned"]])
        if not items: add(Text("Aucune discussion pour l'instant.", 13, TEXT_2, wrap=True))

    def conv_row(self, it):
        cid, active = it["id"], it["id"] == self.conv_id
        r = Clickable(bg=SURFACE if active else None, radius=10); r.setToolTip(it["title"])
        rl = hlay(r, (10, 2, 0, 2), 0)
        col = QWidget(); cl = vlay(col, (0, 0, 0, 0), 1)
        cl.addWidget(ElideLabel(it["title"], 14, TEXT)); cl.addWidget(Text("Épinglée" if it["pinned"] else self.when(it["updated"]), 12, TEXT_2))
        rl.addWidget(col, 1)
        pin = IconButton("push_pin" if it["pinned"] else "push_pin_outlined", 16, ACCENT if it["pinned"] else TEXT_2, 32,
                         "Désépingler" if it["pinned"] else "Épingler (garder)")
        dele = IconButton("delete_outline", 16, TEXT_2, 32, "Supprimer cette discussion")
        pin.clicked.connect(lambda c=cid: self.toggle_pin(c)); dele.clicked.connect(lambda c=cid: self.delete_conversation(c))
        rl.addWidget(pin); rl.addWidget(dele)
        r.clicked.connect(lambda c=cid: self.open_conversation(c))
        return r

    def engine_turns(self, cid):
        c = self.store.get(cid)
        return [t for t in (c["turns"] if c else []) if not history.is_private(t)]

    @staticmethod
    def agenda_ok(d): return isinstance(d, dict) and isinstance(d.get("days"), list)
    @staticmethod
    def mails_ok(d): return isinstance(d, dict) and isinstance(d.get("boxes"), list) and all(isinstance(b, dict) and isinstance(b.get("mails"), list) for b in d["boxes"])
    @staticmethod
    def veille_ok(d): return isinstance(d, dict) and isinstance(d.get("models"), list) and isinstance(d.get("articles"), list)

    @staticmethod
    def weather_ok(d):
        """Carte météo : forme stricte (fabriquée par le code) ; sinon la réponse reste en texte."""
        num = lambda x: x is None or (isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) < 1e7)
        txt = lambda x: x is None or isinstance(x, str)
        if not (isinstance(d, dict) and isinstance(d.get("days"), list) and 1 <= len(d["days"]) <= 8): return False
        if not all(txt(d.get(k)) for k in ("place", "region", "lead", "span")): return False
        now = d.get("now")
        if now is not None and not (isinstance(now, dict) and all(num(now.get(k)) for k in ("temp", "feels", "code")) and txt(now.get("desc"))): return False
        return all(isinstance(x, dict) and all(num(x.get(k)) for k in ("code", "tmin", "tmax", "mm", "prob", "wind", "gusts"))
                   and all(txt(x.get(k)) for k in ("label", "desc", "sunrise", "sunset")) for x in d["days"])

    def render_turn(self, t):
        """Un échange de l'historique redessiné COMME À L'ORIGINE (texte, capsules, cartes, boutons, sources)."""
        w = QWidget(); w.lay = vlay(w, (0, 0, 0, 0), 16)
        try:
            extra = t.get("extra") or {}
            text = (t["part"] + "\n\n" + t["a"]) if t.get("part") else t["a"]
            block = self.ai_block(text, t["sources"], extra.get("actions"),
                                  extra.get("agenda") if self.agenda_ok(extra.get("agenda")) else None,
                                  extra.get("mails") if self.mails_ok(extra.get("mails")) else None,
                                  extra.get("veille") if self.veille_ok(extra.get("veille")) else None,
                                  extra.get("note") if extra.get("note") in NOTE_TEXTS else None,
                                  extra.get("weather") if self.weather_ok(extra.get("weather")) else None)
            if not t.get("part"): w.lay.addWidget(self.question_text(t["q"]))
            w.lay.addWidget(block)
        except Exception as ex:
            print(f"[Historique] un échange n'a pas pu être redessiné à l'identique ({type(ex).__name__}) : texte seul affiché.")
            w = QWidget(); w.lay = vlay(w, (0, 0, 0, 0), 16)
            w.lay.addWidget(self.question_text(t["q"])); w.lay.addWidget(self.ai_block(t["a"], t["sources"]))
        return w

    def clear_chat(self):
        while self.chat_lay.count() > 1:
            wdg = self.chat_lay.takeAt(0).widget()
            if wdg: wdg.setParent(None); wdg.deleteLater()

    def show_welcome(self):
        self.clear_chat(); self.stack.setCurrentIndex(0)

    def open_conversation(self, cid):
        if self.is_busy():
            self.flash_hint("Attends la fin de la réponse avant de changer de discussion."); return
        c = self.store.get(cid)
        if c is None:
            self.refresh_sidebar(); return
        self.clear_chat()
        for t in c["turns"]: self.chat_lay.insertWidget(self.chat_lay.count() - 1, self.render_turn(t))
        self.conv_id, self.last_question = cid, None
        self._tokens_new_discussion()
        self.show_chat()
        if self.assistant: self.assistant.restore_history(self.engine_turns(cid))
        self.refresh_sidebar()
        self.scroll_to_end()

    def _tokens_new_discussion(self):
        """Compteur « Discussion » : celui de la discussion qu'on vient d'ouvrir (0 pour une nouvelle)."""
        self.conv_tok_pending = 0
        n = self.store.tokens(self.conv_id)
        self.tok_dot.set_color(TEXT_2)
        self.tok_detail.setText("Aucune réponse pour l'instant" if n == 0 else "Total de cette discussion")
        self._show_token_total()

    def new_conversation(self):
        if self.is_busy():
            self.flash_hint("Attends la fin de la réponse avant de changer de discussion."); return
        self.conv_id, self.last_question = None, None
        self._tokens_new_discussion()
        self.show_welcome()
        if self.assistant: self.assistant.reset_conversation()
        self.refresh_sidebar()
        self.text_input.setFocus()

    def toggle_pin(self, cid):
        c = self.store.get(cid)
        if c is not None: self.store.pin(cid, not c["pinned"])
        self.refresh_sidebar()

    def delete_conversation(self, cid):
        if cid == self.conv_id and self.is_busy():
            self.flash_hint("Attends la fin de la réponse avant de supprimer cette discussion."); return
        self.store.delete(cid)
        if cid == self.conv_id: self.new_conversation()
        else: self.refresh_sidebar()

    # ================================================================== disposition
    def apply_layout(self):
        w = self.root.width() or self.width()
        avail = int(w - (SIDEBAR_W + 1 if self.sidebar_open else 0))
        self.brave_state["avail"] = avail
        self.refresh_brave()
        cw = max(420, min(CONTENT_W, avail - 48))
        side = max(24, (avail - cw) // 2)
        self.chat_lay.setContentsMargins(side, 36, side, 24)
        self.input_bar.setFixedWidth(cw); self.pdf_chip.setFixedWidth(cw)
        self.place_help_button()
        QTimer.singleShot(0, self.place_help_button)        # une 2e fois quand Qt a fini de placer la barre de saisie

    def place_help_button(self):
        """« Aides » en bas à droite, sur la ligne du texte d'aide, sous la barre de saisie (jamais par-dessus) ;
        seulement l'icône s'il toucherait ce texte (fenêtre étroite)."""
        r = self.root.rect()
        x0 = SIDEBAR_W + 1 if self.sidebar_open else 0
        center = (x0 + r.width()) / 2                          # milieu de la colonne de conversation
        half_hint = self.hint.fontMetrics().horizontalAdvance(self.hint.text() or "Micro allumé · Athena t'écoute et te répond à voix haute") / 2
        bar_bottom = self.input_bar.mapTo(self.root, QPoint(0, self.input_bar.height())).y()
        for full in (True, False):
            self.help_label.setVisible(full); self.help_btn.adjustSize()
            left = r.width() - self.help_btn.width() - 16
            if left > center + half_hint + 12: break
        y = r.height() - self.help_btn.height() - 10
        if y < bar_bottom + 2:                                  # pas la place sous la barre : à côté, dans la marge de droite
            y = max(0, bar_bottom - self.help_btn.height())
        self.help_btn.move(r.width() - self.help_btn.width() - 16, y)
        self.help_btn.raise_()
        for name in ("drop_overlay", "st_modal", "audio_modal", "rem_overlay", "rtm_overlay", "rt_modal"):
            ov = getattr(self, name, None)
            if ov is not None and ov.isVisible(): ov.raise_()                  # un calque ouvert reste au-dessus du bouton

    def open_help(self):
        if os.path.isfile(HELP_PAGE): QDesktopServices.openUrl(QUrl.fromLocalFile(HELP_PAGE))
        else: self.flash_hint("La page d'aide est introuvable (assets\\aide.html) : réinstalle Athena ou lis le README.")

    def eventFilter(self, obj, ev):
        if obj is self.root and ev.type() == QEvent.Resize:
            r = self.root.rect()
            for ov in (self.drop_overlay, self.st_modal, self.audio_modal, self.rem_overlay, self.rtm_overlay, self.rt_modal): ov.setGeometry(r)
            if getattr(self, "load_overlay", None) is not None:
                self.load_overlay.setGeometry(self.root.geometry()); self.load_overlay.raise_()
            if getattr(self, "wz", None) is not None:
                self.size_onboarding()
                if self.wz.isVisible(): self.wz.raise_()
            if getattr(self, "rem_popup", None) is not None:
                self.rem_popup.setGeometry(self.root.geometry())
                if self.rem_popup.isVisible(): self.rem_popup.raise_()
            self.size_routines_box(); self.size_settings_box()
            if self.rem_panel.isVisible(): self.position_reminders()
            if self.rtm_panel.isVisible(): self.position_routines_menu()
            self.apply_layout()
        return super().eventFilter(obj, ev)

    def toggle_sidebar(self):
        self.sidebar_open = not self.sidebar_open
        self.sidebar.setVisible(self.sidebar_open); self.side_line.setVisible(self.sidebar_open)
        self.head_brand.setVisible(not self.sidebar_open)
        self.fit_header()
        self._save_ui_pref("sidebar", self.sidebar_open)
        self.apply_layout()

    @staticmethod
    def _save_ui_pref(key, value):
        prefs = engine.load_prefs()
        engine.save_prefs({**prefs, "ui": {**(prefs.get("ui") if isinstance(prefs.get("ui"), dict) else {}), key: value}})

    def bring_to_front(self):
        """Rappel qui sonne : la fenêtre est restaurée si elle est réduite, puis passée devant (sans jamais planter l'interface)."""
        try:
            self.setWindowState((self.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
            self.show(); self.raise_(); self.activateWindow()
            QApplication.alert(self, 0)
        except Exception as ex:
            print(f"[UI] mise au premier plan impossible : {ex}")

    # ================================================================== messages venant du moteur
    def handle_ui_message(self, msg_type, data):
        if msg_type == "mode":
            self.mic_on = (data == "oral")
            self.refresh_mic(); self.refresh_hint(); self.refresh_welcome()
        elif msg_type == "tokens":
            running = data.get("state") == "run"
            self.tok_dot.set_color(ACCENT if running else TEXT_2)
            self._count_total_tokens(data, running)
            try:
                el = float(data.get("elapsed", 0))
                self.tok_detail.setText(f"Réponse en cours : {self.tok_pending} tokens  ·  {el:.1f} s" if running
                                        else f"Dernière : {self._fmt_int(data.get('tokens', 0))} tokens  ·  {float(data.get('tps', 0)):.0f} tok/s  ·  {el:.1f} s")
            except (TypeError, ValueError): pass
        elif msg_type == "mic_rec_done":
            if self.mt_mode == "play":
                self.mt_mode = None; self._mic_done(data if isinstance(data, str) else None)
        elif msg_type == "mic_msg":
            if isinstance(data, str): self.mt_verdict.set_color(ACCENT); self.mt_verdict.setText(data)
        elif msg_type == "places":
            self.render_places(data)                            # ignoré si une autre recherche a été lancée depuis
        elif msg_type == "models":
            if isinstance(data, dict): self.md_info = data
            if self._tab_on("modele"): self.render_models()
        elif msg_type == "pull":
            if self.pull and data.get("name") == self.pull["name"]:
                self.pull["done"], self.pull["total"] = int(data.get("done") or 0), int(data.get("total") or 0)
                self.update_pull_widgets()
        elif msg_type == "pull_done":
            name, self.pull = data.get("name"), None
            if data.get("ok"):
                print(f"[Modèle] {name} téléchargé.")
                self.models_note(f"{name} est installé : clique sur « Utiliser » pour passer dessus.")
            elif data.get("error"):
                print(f"[Modèle] téléchargement de {name} : {data['error']}")
                self.pull_error[name] = data["error"]
            else:
                print(f"[Modèle] téléchargement de {name} annulé.")
                self.models_note("Téléchargement annulé : il reprendra où il en était si tu le relances.")
            self.refresh_model_summary()
            if self._tab_on("modele"): self.render_models()
            threading.Thread(target=lambda: self.ui_queue.put(("models", engine.models_info())), daemon=True).start()
        elif msg_type == "model_switch":
            ok, msg = (data if isinstance(data, tuple) and len(data) == 2 else (False, "Changement de modèle impossible."))
            if not ok: self.load_overlay.finish()
            self.flash_hint(msg); self.refresh_model_summary(); self.md_info = None
        elif msg_type == "loaded":
            self.load_overlay.finish(data if data in ("modele", "voix") else None)
        elif msg_type == "status":
            self.set_status(data)
            thinking = any(k in data for k in THINKING_STATUS)
            if self.routine_active and thinking and self.current_turn is None:
                self.current_turn = self.new_turn()
            if self.current_turn is not None and thinking: self.show_pending(data.replace("...", "…"))
            else: self.hide_pending()
        elif msg_type == "routine":
            self.routine_active = bool(data)
            self.stop_btn.setVisible(self.routine_active)
            if not self.routine_active:
                self.hide_pending(); self.current_turn = None
        elif msg_type == "user_text":
            self.hide_pending(); self.show_chat()
            self.pending_sources, self.pending_actions, self.pending_agenda, self.pending_mails, self.pending_veille, self.pending_note, self.pending_weather = [], [], None, None, None, None, None
            self.last_question, self.turn_private = data, False
            self.current_turn = self.new_turn(self.question_text(data))
        elif msg_type == "quit":
            self.shutdown()
        elif msg_type == "action":
            if data in ("mail", "agenda_connect"): self.pending_actions.append(data)
        elif msg_type == "agenda":
            self.pending_agenda = data if self.agenda_ok(data) else None
        elif msg_type == "veille":
            self.pending_veille = data if self.veille_ok(data) else None
        elif msg_type == "weather":
            self.pending_weather = data if self.weather_ok(data) else None
        elif msg_type == "mails":
            self.pending_mails = data if self.mails_ok(data) else None
        elif msg_type == "tavily":
            self.brave_state["tavily"] = data if isinstance(data, dict) else None
            self.refresh_brave()
        elif msg_type == "usage":
            self.brave_state["info"] = data if isinstance(data, dict) else None
            self.refresh_brave()
        elif msg_type == "reminders":
            self.refresh_reminders(data)
        elif msg_type == "reminder":
            info = reminder_popup_info(data)
            if info is None: return
            icon, title, body, when, kind, chat = info
            self.show_chat()
            self.add_to_chat(self.ai_block(chat))           # une trace dans la conversation (jamais enregistrée dans l'historique)
            self.rem_popup.add(icon, title, body, when)
            self.rem_popup.show_over(self.root.geometry())
            print(f"[UI] fenêtre de rappel affichée ({kind})")   # jamais le texte du rappel dans le journal
            self.bring_to_front()
        elif msg_type == "call":                     # réponse d'un essai fait dans un fil (onglet Clés et services, accueil)
            if callable(data): data()
        elif msg_type == "hint":
            self.flash_hint(str(data)[:160])
        elif msg_type == "document":
            if self.pdf_info_ok(data):
                if isinstance(data, dict) and "error" in data:
                    self.flash_hint(data["error"][:160])
                else:
                    self.refresh_pdf(data)
                    if data and data.get("warn"): self.flash_hint(str(data["warn"])[:160])
        elif msg_type == "note":
            self.pending_note = data if data in NOTE_TEXTS else None
        elif msg_type == "private":
            self.turn_private = True
        elif msg_type == "sources":
            self.pending_sources = [s for s in data if isinstance(s, dict) and str(s.get("url", "")).lower().startswith(("http://", "https://"))]
        elif msg_type == "ai_text":
            self.hide_pending(); self.show_chat()
            if self.current_turn is None: self.current_turn = self.new_turn()
            self.current_turn.lay.addWidget(self.ai_block(data, self.pending_sources, self.pending_actions, self.pending_agenda,
                                                         self.pending_mails, self.pending_veille, self.pending_note, self.pending_weather))
            self.scroll_to_end()
            extra = {"actions": self.pending_actions, "agenda": self.pending_agenda, "mails": self.pending_mails,
                     "veille": self.pending_veille, "note": self.pending_note, "weather": self.pending_weather}
            self.pending_actions, self.pending_agenda, self.pending_mails, self.pending_veille, self.pending_note = [], None, None, None, None
            self.pending_weather = None
            question, saved, part = self.last_question, data, None
            if question is None and self.routine_active:
                title, sep, rest = data.partition("\n\n")
                question, saved = title.strip()[:80], (rest or data)
                if sep and rest: part = title
            if question is not None:
                self.conv_id = self.store.add_turn(self.conv_id, question, saved, self.pending_sources, private=self.turn_private, extra=extra,
                                                   part=part, keep_private=engine.HISTORY_KEEP_PRIVATE, tokens=self.conv_tok_pending)
                self.conv_tok_pending = 0
                self.refresh_sidebar()
            self.last_question, self.turn_private = None, False
            self.pending_sources = []
            self.current_turn = None
        elif msg_type == "stop":
            self.load_overlay.finish()                   # arrêt ou échec du démarrage : le message et « Relancer » restent accessibles
            self.hide_pending(); self.current_turn = None; self.routine_active = False
            self.stop_btn.setVisible(False)
            self.last_question, self.turn_private = None, False
            self.assistant = None
            self.refresh_pdf(None); self.set_run_button("off"); self.set_status("Hors ligne"); self.refresh_hint(); self.refresh_welcome()
            if self.stack.currentIndex() == 1: self.add_to_chat(self.system_note("Système arrêté."))

    def process_ui_queue(self):
        while True:
            try: msg_type, data = self.ui_queue.get_nowait()
            except queue.Empty: break
            try: self.handle_ui_message(msg_type, data)
            except Exception as ex: print(f"[UI] erreur sur le message {msg_type} : {ex}")

    # ================================================================== actions
    def start_ia(self):
        self.assistant = engine.AssistantEngine(self.callbacks)
        if self.conv_id: self.assistant.restore_history(self.engine_turns(self.conv_id))
        self.set_run_button("on"); self.set_status("Chargement des modèles..."); self.refresh_hint(); self.refresh_welcome()
        self.show_loading("modele", f"Chargement du modèle…\n{engine.MODEL_NAME}")      # tout de suite, sans fondu : l'interface n'est jamais vue utilisable avant
        threading.Thread(target=self.assistant.start, args=(self.mic_on, self.audio_in or None, self.audio_out or None), daemon=True).start()

    def show_loading(self, kind, text, fade_in=False):
        """Écran de chargement par-dessus l'interface (voir LoadingOverlay) ; l'interface dessous est désactivée."""
        self.load_overlay.setGeometry(self.root.geometry())
        self.root.setEnabled(False)
        self._welcome_visible(False)             # le titre « Athena » de l'accueil ne se mélange pas à l'icône
        ver = athena_version() if kind == "modele" else ""                # la version, seulement pour le chargement du modèle
        self.load_overlay.start(kind, text, fade_in, top=f"Athena {ver}" if ver else "")
        if self.wz.isVisible(): self.wz.raise_()                         # l'accueil du premier lancement reste utilisable pendant le chargement
        if self.rem_popup.isVisible(): self.rem_popup.raise_()           # un rappel qui a sonné reste visible par-dessus

    def _welcome_visible(self, on):
        self.welcome_title.setVisible(on); self.welcome_sub.setVisible(on)

    def _loading_closed(self):
        self.root.setEnabled(True); self._welcome_visible(True)
        if not self.closing: self.text_input.setFocus()

    def on_run_click(self):
        if self.assistant is None: self.start_ia()

    def shutdown(self):
        """Ferme Athena proprement : arrête le moteur, libère la VRAM (décharge le modèle d'Ollama), puis ferme la fenêtre."""
        if self.closing: return
        self.closing = True
        if self.mt_mode: self.stop_mic_test(resume=False)
        try:                                              # une réponse en cours compte ce qu'elle a déjà produit
            self._save_token_total()
            if self.tok_pending and self.conv_id: self.store.add_tokens(self.conv_id, self.tok_pending)
        except Exception: pass
        if self.pull: self.pull["cancel"].set()           # un téléchargement de modèle s'arrête (Ollama reprendra là où il en était)
        self.set_status("Fermeture...")
        a, self.assistant = self.assistant, None
        def work():
            try:
                if a: a.stop()
                engine.unload_model(print)
            finally:
                self.quit_ready.emit()
        threading.Thread(target=work, daemon=True).start()

    def _finish_close(self):
        self._closed_ok = True
        self.close()
        QApplication.quit()

    def closeEvent(self, e):
        if self._closed_ok: e.accept(); return
        e.ignore()                     # la croix passe par shutdown() : arrêt du moteur puis libération de la VRAM
        self.shutdown()

    def set_mic(self, on):
        self.mic_on = on
        self.refresh_mic(); self.refresh_hint(); self.refresh_welcome()
        if self.assistant:
            if on:
                if not self.assistant.audio_ready: self.show_loading("voix", "Chargement de la voix…\nWhisper · Kokoro · Vosk", fade_in=True)
                threading.Thread(target=self.assistant.enable_oral, args=(self.audio_in or None, self.audio_out or None), daemon=True).start()
            else:
                self.assistant.disable_oral(); self.set_status("Mode écrit activé")
        if not on: self.text_input.setFocus()

    def toggle_mic(self):
        if self.mt_mode: self.stop_mic_test(resume=False); self.mt_resume = False
        if self.mic_on: self.set_mic(False)
        elif self.audio_confirmed: self.set_mic(True)
        else: self.open_audio_dialog(lambda: self.set_mic(True))

    # --- fenêtre « Audio »
    def open_audio_dialog(self, on_done):
        self._fill_audio_combos(self.dd_in, self.dd_out)
        self.audio_done = on_done
        self.audio_modal.show(); self.audio_modal.raise_()

    def _fill_audio_combos(self, dd_in, dd_out):
        devices = engine.list_audio_devices()
        self._default_in = devices.get("default_input") or ""
        for dd, names, cur in ((dd_in, devices["input"], self.audio_in), (dd_out, devices["output"], self.audio_out)):
            dd.clear(); dd.addItem("Par défaut de Windows", DEFAULT_KEY)
            for n in names: dd.addItem(n, n)
            i = dd.findData(cur) if cur in names else 0
            dd.setCurrentIndex(max(0, i))

    def apply_settings_audio(self):
        """Onglet Audio > Appliquer : enregistré dans prefs.json et appliqué à chaud (micro coupé puis rallumé s'il était allumé)."""
        a, b = self.st_in.currentData(), self.st_out.currentData()
        a_in, a_out = ("" if a in (None, DEFAULT_KEY) else a), ("" if b in (None, DEFAULT_KEY) else b)
        if self.audio_confirmed and (a_in, a_out) == (self.audio_in, self.audio_out):
            self.st_audio_msg.setText("Rien n'a changé."); self.st_audio_msg.show(); return
        self.audio_in, self.audio_out, self.audio_confirmed = a_in, a_out, True
        prefs = engine.load_prefs(); old = prefs.get("audio") if isinstance(prefs.get("audio"), dict) else {}
        engine.save_prefs({**prefs, "audio": {**old, "input": a_in, "output": a_out, "confirmed": True}})
        self.refresh_audio_summary(); self.apply_audio_change()
        self.st_audio_msg.setText("C'est enregistré." + (" Le micro redémarre avec ces appareils." if self.mic_on else ""))
        self.st_audio_msg.show()

    def validate_audio(self):
        a, b = self.dd_in.currentData(), self.dd_out.currentData()
        self.audio_in = "" if a in (None, DEFAULT_KEY) else a
        self.audio_out = "" if b in (None, DEFAULT_KEY) else b
        self.audio_confirmed = True
        prefs = engine.load_prefs(); old = prefs.get("audio") if isinstance(prefs.get("audio"), dict) else {}
        engine.save_prefs({**prefs, "audio": {**old, "input": self.audio_in, "output": self.audio_out, "confirmed": True}})
        self.audio_modal.hide(); self.refresh_audio_summary()
        done, self.audio_done = self.audio_done, None
        if done: done()

    def cancel_audio(self):
        self.audio_done = None; self.audio_modal.hide()

    def apply_audio_change(self):
        if not self.assistant: return
        a_in, a_out, was_on, a = self.audio_in or None, self.audio_out or None, self.mic_on, self.assistant
        def work():
            if was_on:
                a.disable_oral(); time.sleep(0.5); a.enable_oral(a_in, a_out)
            else:
                a.set_audio_devices(a_in, a_out)
        threading.Thread(target=work, daemon=True).start()

    # --- réglages
    def open_settings(self, tab=None):
        self.close_reminders(); self.close_routines_menu()
        self.size_settings_box()
        self.st_modal.setGeometry(self.root.rect()); self.st_modal.show(); self.st_modal.raise_()
        self.show_tab(tab or self.st_tab)                  # le dernier onglet ouvert pendant la session

    def close_settings(self):
        if self.mt_mode: self.stop_mic_test()
        self.st_modal.hide()

    def on_escape(self):
        """Échap ferme la fenêtre des réglages ou un menu ; jamais l'éditeur des routines (on perdrait les changements) ni la fenêtre Audio."""
        if self.rem_popup.isVisible(): self.rem_popup.close_popup(); return
        if self.wz.isVisible(): return                                   # l'accueil se ferme par ses boutons
        if self.rt_modal.isVisible() or self.audio_modal.isVisible(): return
        if self.st_modal.isVisible(): self.close_settings()
        elif self.rem_panel.isVisible(): self.close_reminders()
        elif self.rtm_panel.isVisible(): self.close_routines_menu()

    def _count_total_tokens(self, data, running):
        """Ajoute au total chaque génération terminée ; une génération coupée (Stop) compte
        ce qu'elle avait produit quand la suivante commence."""
        try: n = max(0, int(data.get("tokens", 0)))
        except (TypeError, ValueError): return
        if running:
            if n == 0 and self.tok_pending:          # nouvelle génération : la précédente n'a pas fini
                self._finish_generation(self.tok_pending)
            self.tok_pending = n
        else:
            self.tok_pending = 0
            self._finish_generation(n)
        self._show_token_total()

    def _finish_generation(self, n):
        """Génération terminée (ou coupée) : ajoutée au total et à la discussion ouverte."""
        self.tok_total += n
        self._save_token_total()
        if not (self.conv_id and self.store.add_tokens(self.conv_id, n)):
            self.conv_tok_pending += n               # discussion pas encore enregistrée : ajouté avec son 1er échange

    @staticmethod
    def _fmt_int(n):
        try: return f"{int(n):,}".replace(",", "\u202f")
        except (TypeError, ValueError): return "0"

    def _show_token_total(self):
        conv = self.store.tokens(self.conv_id) + self.conv_tok_pending + self.tok_pending
        self.tok_count.setText(f"{self._fmt_int(conv)} token{'s' if conv > 1 else ''}")
        total = self.tok_total + self.tok_pending
        self.tok_total_label.setText(f"Total : {total:,} token{'s' if total > 1 else ''}".replace(",", "\u202f"))
        self.tok_total_label.setToolTip(f"Tokens générés par l'IA depuis le {self.tok_since}" if self.tok_since
                                        else "Tokens générés par l'IA, toutes discussions et tous lancements confondus")

    @staticmethod
    def _load_token_total():
        stats = engine.load_prefs().get("stats")
        stats = stats if isinstance(stats, dict) else {}
        total, since = stats.get("tokens"), stats.get("depuis")
        total = total if isinstance(total, int) and not isinstance(total, bool) and total >= 0 else 0
        since = since if isinstance(since, str) and len(since) <= 10 else time.strftime("%d/%m/%Y")
        return total, since

    def _save_token_total(self):
        """Écrit le total dans prefs.json (seulement s'il a changé ; les autres réglages sont gardés)."""
        total = self.tok_total + self.tok_pending
        if total == self.tok_saved: return
        prefs = engine.load_prefs()
        if engine.save_prefs({**prefs, "stats": {"tokens": total, "depuis": self.tok_since}}):
            self.tok_saved = total

    def toggle_tokens(self, on):
        self.show_tokens = bool(on)
        self.tokens_area.setVisible(self.show_tokens)
        self._save_ui_pref("tokens", self.show_tokens)

    def toggle_brave(self, on):
        self.show_brave = bool(on)
        self.refresh_brave()
        self._save_ui_pref("brave", self.show_brave)

    def toggle_tavily(self, on):
        self.show_tavily = bool(on)
        self.refresh_brave()
        self._save_ui_pref("tavily", self.show_tavily)

    # --- saisie et documents
    def send_typed_message(self):
        text = self.text_input.text()
        dropped = documents.document_path_from_text(text) if self.assistant else None
        if dropped:
            self.text_input.clear()
            threading.Thread(target=self.assistant.attach_document, args=(dropped,), daemon=True).start()
        elif text.strip() and self.assistant:
            self.text_input.clear()
            threading.Thread(target=self.assistant.process_text, args=(text,), daemon=True).start()
        elif text.strip():
            self.flash_hint("Athena est arrêtée : clique sur « Relancer ».")
        self.text_input.setFocus()

    def attach_file(self, path):
        """Joint un document (le moteur le lit dans un thread ; rien n'est envoyé sur Internet)."""
        if not self.assistant:
            self.flash_hint("Athena est arrêtée : clique sur « Relancer »."); return False
        path = os.path.normpath(path)             # Qt donne des « / » : Windows attend des « \ »
        threading.Thread(target=self.assistant.attach_document, args=(path,), daemon=True).start()
        return True

    def attach_click(self):
        if not self.assistant:
            self.flash_hint("Athena est arrêtée : clique sur « Relancer »."); return
        exts = " ".join("*." + e.lstrip(".") for e in documents.PICKER_EXT)
        path, _ = QFileDialog.getOpenFileName(self, "Choisir un document", "", f"Documents ({exts})")
        if path: self.attach_file(path)

    def paste_files(self):
        """Ctrl+V : si le presse-papiers contient un fichier copié dans l'Explorateur (et pas du texte), on le joint comme avec le trombone.
        Retourne True si un fichier a été joint (le texte ordinaire se colle normalement)."""
        if self.load_overlay.isVisible(): return True        # chargement en cours : rien n'est joint ni collé
        md = QApplication.clipboard().mimeData()
        if not md or not md.hasUrls(): return False
        paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
        paths = [p for p in paths if documents.is_supported_path(p) and os.path.isfile(p)]
        if not paths: return False
        return self.attach_file(paths[0])

    def close_pdf(self):
        if self.assistant: threading.Thread(target=self.assistant.detach_pdf, daemon=True).start()
        else: self.refresh_pdf(None)

    def stop_routine(self):
        if self.assistant: threading.Thread(target=self.assistant.request_stop, daemon=True).start()

    # --- glisser-déposer natif d'un fichier depuis l'Explorateur
    def _dropped_files(self, event):
        md = event.mimeData()
        return [u.toLocalFile() for u in md.urls() if u.isLocalFile()] if md.hasUrls() else []

    def dragEnterEvent(self, e):
        if self.load_overlay.active or self.load_overlay.isVisible(): return
        if self._dropped_files(e):
            e.acceptProposedAction(); self.drop_overlay.setGeometry(self.root.rect()); self.drop_overlay.raise_(); self.drop_overlay.show()

    def dragLeaveEvent(self, e): self.drop_overlay.hide()

    def dropEvent(self, e):
        self.drop_overlay.hide()
        files = self._dropped_files(e)
        if not files: return
        e.acceptProposedAction()
        ok = [p for p in files if documents.is_supported_path(p) and os.path.isfile(p)]
        if not ok:
            self.flash_hint("Format non pris en charge (PDF, Word, Excel, PowerPoint, OpenDocument ou texte)."); return
        self.attach_file(ok[0])
        if len(files) > 1: self.flash_hint("Plusieurs fichiers déposés : seul le premier est joint (un document à la fois).")


def install_french(app):
    """Menus et boutons standard de Qt en français (clic droit dans une zone de texte : Annuler, Couper, Coller…).
    Traductions livrées avec PySide6 ; absentes = menus en anglais, sans erreur."""
    from PySide6.QtCore import QLibraryInfo, QTranslator
    app._translators = []                                     # gardés : un traducteur détruit cesse de traduire
    folder = QLibraryInfo.path(QLibraryInfo.TranslationsPath)
    for name in ("qtbase_fr", "qt_fr"):
        tr = QTranslator(app)
        if tr.load(name, folder):
            app.installTranslator(tr); app._translators.append(tr)
    return bool(app._translators)


APP_MUTEX = "Athena-assistant-local"      # même nom que « AppMutex » de installateur\athena.iss : l'installateur sait qu'Athena est ouverte


def hold_app_mutex():
    """Signale à Windows qu'Athena est ouverte (l'installateur et sa mise à jour demandent alors de la fermer)."""
    try:
        import ctypes
        return ctypes.windll.kernel32.CreateMutexW(None, False, APP_MUTEX) or None
    except (AttributeError, OSError):
        return None


def main():
    import faulthandler
    if not faulthandler.is_enabled() and sys.__stderr__ is not None:    # lancé avec la console (Athena-console.bat) : plantage d'une bibliothèque en C affiché
        try: faulthandler.enable(file=sys.__stderr__, all_threads=True)
        except (ValueError, OSError, AttributeError): pass
    import logs
    logs.install()                       # l'heure en début de chaque ligne de la console
    app = QApplication.instance() or QApplication(sys.argv)
    app._athena_mutex = hold_app_mutex()                       # gardé ouvert jusqu'à la fermeture d'Athena
    install_french(app)
    app.setFont(make_font(14))
    app.setStyleSheet(f"QToolTip {{ background: {PANEL}; color: {TEXT}; border: 1px solid {BORDER}; padding: 6px 8px; font-size: 13px; }}")
    load_icon_font(ASSETS_DIR)
    win = AthenaWindow()
    win.place_on_screen(app.primaryScreen())                   # fenêtre en % de l'écran, centrée
    win.show()
    win.place_on_screen(app.primaryScreen())                   # de nouveau : les bordures de la fenêtre sont maintenant connues
    if engine.WINDOW_MAXIMIZED: win.showMaximized()            # agrandie ; le bouton □ de Windows rend la taille en % de l'écran
    win.follow_screen()
    win.begin()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
