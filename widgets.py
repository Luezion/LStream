"""Design system do LStream (mesma família visual do LChat/LLyrics): temas escuro/claro e widgets."""
import math
import os

from PySide6.QtCore import Property, QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QPushButton, QWidget

from config import data_dir

THEMES = {
    "dark": {
        "BG": "#0B0C10",
        "SURFACE": "#101218",
        "CARD": "#141720",
        "CONTROL": "#1B1F2B",
        "CONTROL_HOVER": "#232838",
        "CONTROL_PRESS": "#161923",
        "DISABLED_BG": "#13161E",
        "NAV_HOVER": "#161A24",
        "SCROLL": "#262C3D",
        "SCROLL_HOVER": "#363F57",
        "GROOVE": "#262C3D",
        "TRACK_OFF": "#2B3144",
        "LINE": "#212635",
        "LINE_STRONG": "#2D3448",
        "BORDER_HOVER": "#424D69",
        "TEXT": "#F3F5FA",
        "MUTED": "#8B95A9",
        "SUBTLE": "#5F687D",
        "ACC": "#3B82F6",
        "ACC_HOVER": "#5294FF",
        "ACC_PRESSED": "#2563EB",
        "ACC_SOFT": "#172542",
        "OK": "#22C55E",
        "OK_SOFT": "#122B1E",
        "WARN": "#F59E0B",
        "WARN_SOFT": "#2C2210",
        "ERR": "#EF4444",
        "DANGER_BG": "#2A161A",
        "KNOB": "#FFFFFF",
    },
    "light": {
        "BG": "#E8E4DC",
        "SURFACE": "#DFDAD0",
        "CARD": "#F1EDE6",
        "CONTROL": "#E5E0D6",
        "CONTROL_HOVER": "#DAD4C8",
        "CONTROL_PRESS": "#CFC8BA",
        "DISABLED_BG": "#E2DDD3",
        "NAV_HOVER": "#D8D2C6",
        "SCROLL": "#C4BDB0",
        "SCROLL_HOVER": "#ABA395",
        "GROOVE": "#CBC4B7",
        "TRACK_OFF": "#C3BBB0",
        "LINE": "#D2CBC0",
        "LINE_STRONG": "#BFB7A8",
        "BORDER_HOVER": "#9C9486",
        "TEXT": "#1E2028",
        "MUTED": "#5C6170",
        "SUBTLE": "#888D9B",
        "ACC": "#2563EB",
        "ACC_HOVER": "#1D4ED8",
        "ACC_PRESSED": "#1E40AF",
        "ACC_SOFT": "#D5E2F8",
        "OK": "#15803D",
        "OK_SOFT": "#D7EEDF",
        "WARN": "#B45309",
        "WARN_SOFT": "#F3E5CE",
        "ERR": "#DC2626",
        "DANGER_BG": "#F3DCDC",
        "KNOB": "#F7F5F0",
    },
}

_theme_name = "dark"


def set_theme(name):
    global _theme_name
    _theme_name = "light" if name == "light" else "dark"


def theme_name():
    return _theme_name


def T():
    return THEMES[_theme_name]


def build_style():
    t = T()
    return f"""
* {{ font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 13px; color: {t['TEXT']}; }}
#root {{ background: {t['BG']}; }}
#topbar {{ background: {t['SURFACE']}; border-bottom: 1px solid {t['LINE']}; }}
#topbar QLabel {{ background: transparent; }}
#versionBadge {{ background: {t['CONTROL']}; border: 1px solid {t['LINE']}; border-radius: 6px; padding: 2px 7px;
                 font-size: 11px; color: {t['MUTED']}; font-weight: 500; }}
#statusPill {{ background: {t['CARD']}; border: 1px solid {t['LINE']}; border-radius: 13px; padding: 4px 12px;
               font-size: 12px; color: {t['TEXT']}; font-weight: 600; }}
#navPillWrap {{ background: {t['BG']}; border: 1px solid {t['LINE']}; border-radius: 10px; padding: 3px; }}
QPushButton#navBtn {{ background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 6px 16px;
                      color: {t['MUTED']}; font-weight: 600; }}
QPushButton#navBtn:hover {{ color: {t['TEXT']}; background: {t['NAV_HOVER']}; }}
QPushButton#navBtn:checked {{ background: {t['CONTROL']}; color: {t['TEXT']};
                              border: 1px solid {t['LINE_STRONG']}; }}
QScrollArea, #page {{ background: {t['BG']}; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 7px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {t['SCROLL']}; border-radius: 3px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: {t['SCROLL_HOVER']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
#card {{ background: {t['CARD']}; border: 1px solid {t['LINE']}; border-radius: 14px; }}
#statTile {{ background: {t['CONTROL']}; border: 1px solid {t['LINE']}; border-radius: 10px; }}
#statTile QLabel {{ background: transparent; }}
#cardHeader {{ font-size: 14px; font-weight: 600; color: {t['TEXT']}; background: transparent; }}
#cardSub {{ font-size: 12px; color: {t['MUTED']}; background: transparent; }}
#divider {{ background: {t['LINE']}; min-height: 1px; max-height: 1px; }}
#rowLabel {{ font-size: 13px; color: {t['TEXT']}; background: transparent; }}
#caption {{ font-size: 11px; color: {t['MUTED']}; background: transparent; }}
#pageTitle {{ font-size: 20px; font-weight: 700; color: {t['TEXT']}; }}
#pageSub {{ font-size: 12px; color: {t['MUTED']}; }}
#metricVal {{ font-size: 17px; font-weight: 700; color: {t['TEXT']}; background: transparent; }}
#badge {{ border-radius: 10px; padding: 2px 9px; font-size: 11px; font-weight: 600; }}
#segWrap {{ background: {t['BG']}; border: 1px solid {t['LINE']}; border-radius: 9px; padding: 3px; }}
QPushButton#segBtn {{ background: transparent; border: 1px solid transparent; border-radius: 6px; padding: 4px 11px;
                      color: {t['MUTED']}; font-weight: 600; font-size: 12px; }}
QPushButton#segBtn:hover {{ color: {t['TEXT']}; background: {t['NAV_HOVER']}; }}
QPushButton#segBtn:checked {{ background: {t['CONTROL']}; color: {t['TEXT']};
                              border: 1px solid {t['LINE_STRONG']}; }}
QComboBox, QLineEdit, QSpinBox {{ background: {t['CONTROL']}; border: 1px solid {t['LINE_STRONG']}; border-radius: 8px;
                                  padding: 6px 10px; min-height: 18px; color: {t['TEXT']}; }}
QComboBox:hover, QLineEdit:hover, QSpinBox:hover {{ border-color: {t['BORDER_HOVER']}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {t['ACC']}; }}
QLineEdit:read-only {{ color: {t['TEXT']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: {t['CARD']}; border: 1px solid {t['LINE_STRONG']}; border-radius: 8px;
                               selection-background-color: {t['ACC_SOFT']}; selection-color: {t['TEXT']};
                               outline: none; padding: 4px; }}
QPlainTextEdit#logView {{ background: {t['SURFACE']}; border: 1px solid {t['LINE']}; border-radius: 12px;
                          padding: 10px; font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 12px;
                          color: {t['TEXT']}; }}
QPushButton {{ background: {t['CONTROL']}; border: 1px solid {t['LINE_STRONG']}; border-radius: 8px;
               padding: 6px 13px; font-weight: 500; }}
QPushButton:hover {{ border-color: {t['BORDER_HOVER']}; background: {t['CONTROL_HOVER']}; }}
QPushButton:pressed {{ background: {t['CONTROL_PRESS']}; }}
QPushButton:disabled {{ color: {t['SUBTLE']}; border-color: {t['LINE']}; background: {t['DISABLED_BG']}; }}
QPushButton#primary {{ background: {t['ACC']}; color: #FFFFFF; border: 1px solid {t['ACC']}; font-weight: 600; }}
QPushButton#primary:hover {{ background: {t['ACC_HOVER']}; border-color: {t['ACC_HOVER']}; }}
QPushButton#primary:pressed {{ background: {t['ACC_PRESSED']}; border-color: {t['ACC_PRESSED']}; }}
QPushButton#subtle {{ background: transparent; border: 1px solid {t['LINE_STRONG']}; color: {t['MUTED']};
                      padding: 5px 10px; font-size: 12px; }}
QPushButton#subtle:hover {{ color: {t['TEXT']}; border-color: {t['BORDER_HOVER']}; background: {t['CONTROL']}; }}
QPushButton#danger {{ background: transparent; border: 1px solid {t['LINE_STRONG']}; color: {t['MUTED']};
                      padding: 5px 10px; font-size: 12px; }}
QPushButton#danger:hover {{ border-color: {t['ERR']}; color: {t['ERR']}; background: {t['DANGER_BG']}; }}
QPushButton#stopBtn {{ background: {t['DANGER_BG']}; border: 1px solid {t['ERR']}; color: {t['ERR']};
                       font-weight: 600; padding: 6px 13px; }}
QPushButton#stopBtn:hover {{ background: {t['ERR']}; color: #FFFFFF; }}
#footer {{ background: {t['SURFACE']}; border-top: 1px solid {t['LINE']}; }}
a {{ color: {t['ACC']}; }}
"""


def app_icon_pixmap(size=64):
    """Logo vetorial do LStream: sinal de transmissão em gradiente azul/violeta."""
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = float(size)
    g = QLinearGradient(0, 0, s, s)
    g.setColorAt(0.0, QColor("#3B82F6"))
    g.setColorAt(1.0, QColor("#8B5CF6"))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(QRectF(s * 0.06, s * 0.06, s * 0.88, s * 0.88), s * 0.24, s * 0.24)

    # Ponto central + arcos de broadcast
    cx, cy = s * 0.5, s * 0.52
    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(QPointF(cx, cy), s * 0.095, s * 0.095)
    pen = QPen(QColor("#FFFFFF"), max(1.8, s * 0.075), Qt.SolidLine, Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    for r in (s * 0.21, s * 0.33):
        rect = QRectF(cx - r, cy - r, r * 2, r * 2)
        p.drawArc(rect, 135 * 16, 90 * 16)
        p.drawArc(rect, -45 * 16, 90 * 16)
    p.end()
    return pm


def nav_icon(kind, color=None, size=16):
    if color is None:
        color = T()["MUTED"]
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    s = float(size)
    if kind == "destinations":
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(s * 0.5, s * 0.5), 2.0, 2.0)
        p.setBrush(Qt.NoBrush)
        p.setPen(pen)
        for r in (s * 0.24, s * 0.42):
            rect = QRectF(s * 0.5 - r, s * 0.5 - r, r * 2, r * 2)
            p.drawArc(rect, 135 * 16, 90 * 16)
            p.drawArc(rect, -45 * 16, 90 * 16)
    elif kind == "ingest":
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.20, s * 0.72, s * 0.48), 2.5, 2.5)
        p.drawLine(QPointF(s * 0.36, s * 0.80), QPointF(s * 0.64, s * 0.80))
        p.drawLine(QPointF(s * 0.50, s * 0.68), QPointF(s * 0.50, s * 0.80))
    elif kind == "logs":
        for y, w in ((0.26, 0.70), (0.50, 0.54), (0.74, 0.66)):
            p.drawLine(QPointF(s * 0.16, s * y), QPointF(s * (0.16 + w), s * y))
    else:
        for y, cx in ((0.26, 0.36), (0.50, 0.66), (0.74, 0.42)):
            yy = s * y
            p.drawLine(QPointF(s * 0.14, yy), QPointF(s * 0.86, yy))
            p.setBrush(QColor(T()["SURFACE"]))
            p.drawEllipse(QPointF(s * cx, yy), 2.2, 2.2)
            p.setBrush(Qt.NoBrush)
    p.end()
    return QIcon(pm)


class PlatCard(QFrame):
    """Card com faixa de cor no topo recortada perfeitamente nos cantos arredondados."""

    def __init__(self, accent_color, parent=None):
        super().__init__(parent)
        self._accent = accent_color

    def set_accent(self, color):
        self._accent = color
        self.update()

    def paintEvent(self, e):
        t = T()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        clip = QPainterPath()
        clip.addRoundedRect(r, 14, 14)
        p.save()
        p.setClipPath(clip)
        p.fillRect(self.rect(), QColor(t["CARD"]))
        p.fillRect(QRectF(0, 0, self.width(), 3.5), QColor(self._accent))
        p.restore()
        p.setPen(QPen(QColor(t["LINE"]), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawPath(clip)
        p.end()


class ThemeSwitch(QAbstractButton):
    """Switch sol (claro) <-> lua (escuro). Checked = modo escuro."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(56, 28)
        self._pos = 1.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def _get_pos(self):
        return self._pos

    def _set_pos(self, v):
        self._pos = v
        self.update()

    knob = Property(float, _get_pos, _set_pos)

    def _animate(self, dark):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if dark else 0.0)
        self._anim.start()

    def setChecked(self, dark):
        super().setChecked(dark)
        self._anim.stop()
        self._pos = 1.0 if dark else 0.0
        self.update()

    def paintEvent(self, e):
        t = T()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0.75, 0.75, self.width() - 1.5, self.height() - 1.5)
        p.setPen(QPen(QColor(t["LINE_STRONG"]), 1.0))
        p.setBrush(QColor(t["CONTROL"]))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)

        kx = 3.0 + self._pos * (self.width() - 28.0)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t["ACC"]))
        p.drawEllipse(QRectF(kx, 3.0, 22.0, 22.0))

        sun_active = self._pos < 0.5
        sun_c = QColor("#FFFFFF" if sun_active else t["MUTED"])
        sx, sy = 14.0, 14.0
        p.setPen(QPen(sun_c, 1.4, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(sun_c)
        p.drawEllipse(QPointF(sx, sy), 3.1, 3.1)
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(sx + math.cos(a) * 5.0, sy + math.sin(a) * 5.0),
                       QPointF(sx + math.cos(a) * 6.5, sy + math.sin(a) * 6.5))

        moon_active = self._pos >= 0.5
        moon_c = QColor("#FFFFFF" if moon_active else t["MUTED"])
        mx, my = self.width() - 14.0, 14.0
        outer = QPainterPath()
        outer.addEllipse(QPointF(mx, my), 5.3, 5.3)
        cut = QPainterPath()
        cut.addEllipse(QPointF(mx + 2.4, my - 1.8), 4.6, 4.6)
        p.setPen(Qt.NoPen)
        p.setBrush(moon_c)
        p.drawPath(outer.subtracted(cut))
        p.end()


class TopNav(QWidget):
    """Barra de navegação em pílulas no topo."""
    currentRowChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("navPillWrap")
        self._row = -1
        self._buttons = []
        self._icons = []
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(3, 3, 3, 3)
        self._layout.setSpacing(2)

    def add_tab(self, icon_kind, title, object_name="navBtn"):
        idx = len(self._buttons)
        b = QPushButton(f" {title}" if icon_kind else title)
        b.setObjectName(object_name)
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        if icon_kind:
            b.setIconSize(QSize(15, 15))
            b.setIcon(nav_icon(icon_kind, T()["MUTED"], 15))
        b.clicked.connect(lambda _=False, i=idx: self.setCurrentRow(i))
        self._layout.addWidget(b)
        self._buttons.append(b)
        self._icons.append(icon_kind)

    def currentRow(self):
        return self._row

    def refresh_icons(self):
        t = T()
        for i, (b, kind) in enumerate(zip(self._buttons, self._icons)):
            if not kind:
                continue
            active = i == self._row
            b.setIcon(nav_icon(kind, t["TEXT"] if active else t["MUTED"], 15))

    def setCurrentRow(self, row):
        if row < 0 or row >= len(self._buttons):
            return
        self._row = row
        for i, b in enumerate(self._buttons):
            b.setChecked(i == row)
        self.refresh_icons()
        self.currentRowChanged.emit(row)


class Toggle(QAbstractButton):
    """Interruptor liga/desliga animado."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self._pos = 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(130)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def sizeHint(self):
        return QSize(40, 22)

    def _get_pos(self):
        return self._pos

    def _set_pos(self, v):
        self._pos = v
        self.update()

    knob = Property(float, _get_pos, _set_pos)

    def _animate(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on):
        super().setChecked(on)
        self._anim.stop()
        self._pos = 1.0 if on else 0.0
        self.update()

    def paintEvent(self, e):
        t = T()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(1, 1, 38, 20)
        off, on = QColor(t["TRACK_OFF"]), QColor(t["ACC"])
        k = self._pos
        bg = QColor.fromRgbF(*(off.getRgbF()[j] + (on.getRgbF()[j] - off.getRgbF()[j]) * k for j in range(3)))
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(r, 10, 10)
        x = 3.5 + self._pos * 18.0
        p.setBrush(QColor(t["KNOB"]))
        p.drawEllipse(QRectF(x, 3.5, 15, 15))
        p.end()


class SegmentedControl(QWidget):
    """Seletor em pílulas."""
    changed = Signal(object)

    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.setObjectName("segWrap")
        self._buttons = []
        self._values = []
        h = QHBoxLayout(self)
        h.setContentsMargins(3, 3, 3, 3)
        h.setSpacing(2)
        for val, label in items:
            b = QPushButton(label)
            b.setObjectName("segBtn")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, v=val: self._pick(v, emit=True))
            h.addWidget(b)
            self._buttons.append(b)
            self._values.append(val)
        if self._values:
            self._pick(self._values[0], emit=False)

    def _pick(self, val, emit=False):
        for b, v in zip(self._buttons, self._values):
            b.setChecked(v == val)
        if emit:
            self.changed.emit(val)

    def set_value(self, val):
        self._pick(val, emit=False)


def _arrow_css():
    path = os.path.join(data_dir(), f"seta_{_theme_name}.png")
    if not os.path.exists(path):
        pm = QPixmap(20, 20)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(T()["MUTED"]), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(6, 8), QPointF(10, 12), QPointF(14, 8)])
        p.end()
        pm.save(path)
    url = path.replace("\\", "/")
    return f"\nQComboBox::down-arrow {{ image: url('{url}'); width: 14px; height: 14px; margin-right: 8px; }}\n"
