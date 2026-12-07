"""MEDIA-pagina: nu spelend (hoes, titel, voortgang, knoppen) + Bluetooth-apparaten beheren."""
import time

from PyQt6.QtCore import Qt, QTimer, QRectF
from PyQt6.QtGui import QPainter, QPixmap, QColor, QPen, QFont, QPainterPath
from PyQt6.QtWidgets import (
    QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QSlider, QScrollArea,
    QProgressBar, QSizePolicy, QFrame
)

from bmw.media.cover import CoverFetcher
from bmw.ui.theme import ACCENT, ACCENT_DIM, ACCENT_HI, LINE, BG
from bmw.ui.widgets import heading, vline

COVER = 190
FORGET_CONFIRM_MS = 3000

PAGE_STYLE = f"""
QLabel#npTitle {{ color: {ACCENT_HI}; font-size: 26px; font-weight: 600; }}
QLabel#npArtist {{ color: {ACCENT}; font-size: 17px; }}
QLabel#npAlbum {{ color: {ACCENT_DIM}; font-size: 13px; }}
QLabel#npSource {{ color: {ACCENT_DIM}; font-size: 11px; font-weight: 700; letter-spacing: 3px; }}
QLabel#time {{ color: {ACCENT_DIM}; font-size: 12px; }}
QLabel#devName {{ color: {ACCENT_HI}; font-size: 16px; font-weight: 600; }}
QLabel#devOn {{ color: {ACCENT}; font-size: 10px; font-weight: 700; letter-spacing: 2px; }}
QLabel#devOff {{ color: {ACCENT_DIM}; font-size: 10px; font-weight: 700; letter-spacing: 2px; }}
QPushButton#ctl {{ border-radius: 30px; font-size: 22px; padding: 0px; min-height: 0px; }}
QPushButton#devBtn {{ min-height: 0px; padding: 0px; font-size: 11px; letter-spacing: 1px; }}
QPushButton#devBtn[state="on"] {{ background-color: {ACCENT}; color: {BG}; border: none; }}
QPushButton#devBtn[state="warn"] {{ border-color: {ACCENT}; background-color: {LINE}; }}
QPushButton#modeBtn {{ min-height: 0px; font-size: 11px; letter-spacing: 1px; }}
QPushButton#modeBtn:checked {{ background-color: {ACCENT}; color: {BG}; border-color: {ACCENT}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
"""


def fmt_time(ms):
    s = max(0, int(ms // 1000))
    return f"{s // 60}:{s % 60:02d}"


class CoverView(QWidget):
    """Albumhoes, of een standaard-icoon (noot + eventueel de app-naam) als er geen hoes is."""

    def __init__(self, size=COVER, parent=None):
        super().__init__(parent)
        self.radius = 14 if size >= 100 else 8
        self.setFixedSize(size, size)
        self.pix = None
        self.caption = ""

    def set_cover(self, data, caption=""):
        pix = QPixmap()
        self.pix = pix if data and pix.loadFromData(data) else None
        self.caption = caption
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        path = QPainterPath()
        path.addRoundedRect(rect, self.radius, self.radius)
        if self.pix:
            p.setClipPath(path)
            p.drawPixmap(self.rect(), self.pix.scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation))
            return
        p.setPen(QPen(QColor(LINE), 2))
        p.setBrush(QColor("#0B0605"))
        p.drawPath(path)
        p.setPen(QColor(ACCENT_DIM))
        big = self.width() >= 100
        p.setFont(QFont("DejaVu Sans", 64 if big else 20))
        p.drawText(self.rect().adjusted(0, -12 if big else 0, 0, -12 if big else 0),
                   Qt.AlignmentFlag.AlignCenter, "♪")
        if self.caption and big:
            f = QFont("DejaVu Sans", 10)
            f.setBold(True)
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
            p.setFont(f)
            p.drawText(self.rect().adjusted(0, 0, 0, -14),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
                       self.caption.upper())


class ElidedLabel(QLabel):
    """Label dat te lange tekst afkapt met '…' i.p.v. de layout op te rekken."""

    def __init__(self, name, parent=None):
        super().__init__(parent)
        self.setObjectName(name)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def setText(self, text):
        self._full = text
        self._elide()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def _elide(self):
        super().setText(self.fontMetrics().elidedText(
            self._full, Qt.TextElideMode.ElideRight, max(10, self.width())))


class DeviceRow(QWidget):
    def __init__(self, dev, backend, parent=None):
        super().__init__(parent)
        self.dev, self.backend = dev, backend
        self.setFixedHeight(64)
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(8)

        info = QVBoxLayout()
        info.setSpacing(0)
        name = ElidedLabel("devName")
        name.setText(dev.name)
        if dev.busy:
            status, obj = "BEZIG…", "devOn"
        elif dev.connected:
            status, obj = "VERBONDEN", "devOn"
        elif dev.paired:
            status, obj = "GEKOPPELD", "devOff"
        else:
            status, obj = "IN DE BUURT", "devOff"
        st = QLabel(status)
        st.setObjectName(obj)
        info.addStretch(1)
        info.addWidget(name)
        info.addWidget(st)
        info.addStretch(1)
        row.addLayout(info, 1)

        if dev.paired:
            main = QPushButton("VERBREEK" if dev.connected else "VERBIND")
            main.setProperty("state", "")
            main.clicked.connect(lambda: (backend.disconnect_device if dev.connected
                                          else backend.connect_device)(dev.path))
            self.forget = QPushButton("WIS")
            self.forget.setObjectName("devBtn")
            self.forget.setFixedSize(58, 40)
            self.forget.clicked.connect(self._forget_clicked)
            self._armed = False
            row.addWidget(main)
            row.addWidget(self.forget)
        else:
            main = QPushButton("KOPPEL")
            main.clicked.connect(lambda: backend.pair_device(dev.path))
            row.addWidget(main)
        main.setObjectName("devBtn")
        main.setFixedSize(92, 40)
        main.setEnabled(not dev.busy)
        if dev.connected:
            main.setProperty("state", "")
        elif dev.paired:
            main.setProperty("state", "on")

    def _forget_clicked(self):
        """Eerste tik vraagt bevestiging, tweede tik (binnen 3 s) verwijdert het apparaat."""
        if self._armed:
            self.backend.forget_device(self.dev.path)
            return
        self._armed = True
        self.forget.setText("ZEKER?")
        self.forget.setProperty("state", "warn")
        self.forget.style().unpolish(self.forget)
        self.forget.style().polish(self.forget)
        QTimer.singleShot(FORGET_CONFIRM_MS, self._disarm)

    def _disarm(self):
        try:
            self._armed = False
            self.forget.setText("WIS")
            self.forget.setProperty("state", "")
            self.forget.style().unpolish(self.forget)
            self.forget.style().polish(self.forget)
        except RuntimeError:
            pass  # rij is intussen vervangen


class MediaPage(QWidget):
    def __init__(self, backend, cover_art_online=True, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.fetcher = CoverFetcher(cover_art_online, self)
        self.fetcher.ready.connect(self._cover_ready)
        self._cover_key = None
        self._sig = None
        self._vol_dragging = False
        self.setStyleSheet(PAGE_STYLE)
        self._build()

        self._refresh_timer = QTimer(self)      # bundelt snelle wijzigingen tot één redraw
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(60)
        self._refresh_timer.timeout.connect(self.refresh)
        backend.changed.connect(self._refresh_timer.start)

        self._tick = QTimer(self)               # voortgangsbalk loopt zacht door
        self._tick.timeout.connect(self._update_progress)
        self._tick.start(500)
        self.refresh()

    # ---------- opbouw ----------
    def _build(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(28, 18, 20, 18)
        root.setSpacing(0)

        # links: nu spelend
        left = QVBoxLayout()
        left.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(20)
        self.cover = CoverView()
        top.addWidget(self.cover, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(4)
        self.lbl_source = ElidedLabel("npSource")
        self.lbl_title = ElidedLabel("npTitle")
        self.lbl_artist = ElidedLabel("npArtist")
        self.lbl_album = ElidedLabel("npAlbum")
        text.addWidget(self.lbl_source)
        text.addSpacing(6)
        for w in (self.lbl_title, self.lbl_artist, self.lbl_album):
            text.addWidget(w)
        text.addStretch(1)
        top.addLayout(text, 1)
        left.addLayout(top)

        prog = QHBoxLayout()
        prog.setSpacing(10)
        self.lbl_pos = QLabel("0:00")
        self.lbl_pos.setObjectName("time")
        self.lbl_dur = QLabel("0:00")
        self.lbl_dur.setObjectName("time")
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        prog.addWidget(self.lbl_pos)
        prog.addWidget(self.bar, 1)
        prog.addWidget(self.lbl_dur)
        left.addStretch(1)
        left.addLayout(prog)

        ctl = QHBoxLayout()
        ctl.setSpacing(22)
        ctl.addStretch(1)
        self.btn_prev = self._ctl("⏮", self.backend.previous)
        self.btn_play = self._ctl("▶", self.backend.play_pause, big=True)
        self.btn_next = self._ctl("⏭", self.backend.next)
        for b in (self.btn_prev, self.btn_play, self.btn_next):
            ctl.addWidget(b)
        ctl.addStretch(1)
        left.addLayout(ctl)

        vol = QHBoxLayout()
        vol.setSpacing(14)
        vol.addWidget(heading("VOLUME"))
        self.vol = QSlider(Qt.Orientation.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.sliderPressed.connect(lambda: setattr(self, "_vol_dragging", True))
        self.vol.sliderReleased.connect(lambda: setattr(self, "_vol_dragging", False))
        self.vol.valueChanged.connect(self._vol_changed)
        vol.addWidget(self.vol, 1)
        left.addStretch(1)
        left.addLayout(vol)
        root.addLayout(left, 5)

        root.addSpacing(18)
        root.addWidget(vline())
        root.addSpacing(18)

        # rechts: apparaten
        right = QVBoxLayout()
        right.setSpacing(8)
        right.addWidget(heading("BLUETOOTH"))
        self.lbl_status = QLabel("")
        self.lbl_status.setObjectName("muted")
        self.lbl_status.setWordWrap(True)
        right.addWidget(self.lbl_status)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_host = QWidget()
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 0, 6, 0)
        self.list_layout.setSpacing(0)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(self.list_host)
        right.addWidget(self.scroll, 1)

        modes = QHBoxLayout()
        modes.setSpacing(8)
        self.btn_pair = QPushButton("NIEUWE TELEFOON")
        self.btn_pair.setObjectName("modeBtn")
        self.btn_pair.setCheckable(True)
        self.btn_pair.clicked.connect(lambda on: self.backend.set_pairing_mode(on))
        self.btn_scan = QPushButton("ZOEK IN DE BUURT")
        self.btn_scan.setObjectName("modeBtn")
        self.btn_scan.setCheckable(True)
        self.btn_scan.clicked.connect(lambda on: self.backend.set_scanning(on))
        modes.addWidget(self.btn_pair)
        modes.addWidget(self.btn_scan)
        right.addLayout(modes)
        root.addLayout(right, 4)

    def _ctl(self, glyph, slot, big=False):
        b = QPushButton(glyph)
        b.setObjectName("ctl")
        d = 76 if big else 60
        b.setFixedSize(d, d)
        extra = (f"background-color: {ACCENT}; color: {BG}; border: none; font-size: 28px;"
                 if big else "")
        b.setStyleSheet(f"min-height: {d}px; max-height: {d}px; border-radius: {d // 2}px; "
                        f"padding: 0px; {extra}")
        b.clicked.connect(lambda: slot())
        return b

    # ---------- bijwerken ----------
    def refresh(self):
        s = self.backend.snapshot
        self._refresh_status(s)
        self._refresh_devices(s)
        self._refresh_player(s)

    def _refresh_status(self, s):
        if not s.available:
            self.lbl_status.setText(s.error or "Bluetooth niet beschikbaar")
        elif not s.powered:
            self.lbl_status.setText("Bluetooth staat uit")
        elif s.pairing:
            self.lbl_status.setText(f"Zoek op je telefoon naar “{s.adapter_name}” en kies koppelen. "
                                    "Wacht tot hij hier verschijnt.")
        elif s.scanning:
            self.lbl_status.setText("Zoeken naar apparaten in de buurt…")
        else:
            n = sum(1 for d in s.devices if d.paired)
            self.lbl_status.setText(f"{n} bekende telefoon{'s' if n != 1 else ''} • zichtbaar als “{s.adapter_name}”")
        for btn, state in ((self.btn_pair, s.pairing), (self.btn_scan, s.scanning)):
            btn.blockSignals(True)
            btn.setChecked(state)
            btn.blockSignals(False)
            btn.setEnabled(s.available and s.powered)

    def _refresh_devices(self, s):
        sig = tuple((d.path, d.name, d.paired, d.connected, d.busy) for d in s.devices)
        if sig == self._sig:
            return          # niets veranderd: rijen laten staan (houdt "ZEKER?" en scrollpositie)
        self._sig = sig
        while self.list_layout.count() > 1:
            item = self.list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        paired = [d for d in s.devices if d.paired]
        nearby = [d for d in s.devices if not d.paired]
        idx = 0
        if paired:
            idx = self._add_group("MIJN TELEFOONS", paired, idx)
        if nearby:
            idx = self._add_group("IN DE BUURT", nearby, idx)
        if not s.devices:
            hint = QLabel("Nog geen telefoons.\nTik op NIEUWE TELEFOON om te koppelen.")
            hint.setObjectName("muted")
            self.list_layout.insertWidget(0, hint)

    def _add_group(self, title, devices, idx):
        h = heading(title)
        h.setContentsMargins(0, 10, 0, 4)
        self.list_layout.insertWidget(idx, h)
        idx += 1
        for d in devices:
            self.list_layout.insertWidget(idx, DeviceRow(d, self.backend))
            line = QFrame()
            line.setObjectName("hline")
            self.list_layout.insertWidget(idx + 1, line)
            idx += 2
        return idx

    def _refresh_player(self, s):
        p = s.player
        connected = next((d for d in s.devices if d.connected), None)
        if p and (p.title or p.artist):
            self.lbl_source.setText(" • ".join(x for x in (p.source, p.device_name) if x) or "NU SPELEND")
            self.lbl_title.setText(p.title or "Onbekend nummer")
            self.lbl_artist.setText(p.artist)
            self.lbl_album.setText(p.album)
            self.btn_play.setText("Ⅱ" if p.status == "playing" else "▶")
            key = self.fetcher.key(p.artist, p.album, p.title)
            if key != self._cover_key:
                self._cover_key = key
                self.cover.set_cover(b"", p.source)       # eerst het standaard-icoon
                self.fetcher.request(p.artist, p.album, p.title)   # cache of internet vult de hoes aan
        else:
            self._cover_key = None
            self.cover.set_cover(b"")
            if connected:
                self.lbl_source.setText(connected.name)
                self.lbl_title.setText("Niets aan het afspelen")
                self.lbl_artist.setText("Start muziek op je telefoon")
            else:
                self.lbl_source.setText("GEEN TELEFOON VERBONDEN")
                self.lbl_title.setText("Verbind een telefoon")
                self.lbl_artist.setText("Kies rechts een telefoon of koppel een nieuwe")
            self.lbl_album.setText("")
            self.btn_play.setText("▶")
        controls = bool(p)
        for b in (self.btn_prev, self.btn_play, self.btn_next):
            b.setEnabled(controls)
        self.vol.setEnabled(bool(connected))
        if s.volume is not None and not self._vol_dragging:
            self.vol.blockSignals(True)
            self.vol.setValue(s.volume)
            self.vol.blockSignals(False)
        self._update_progress()

    def _update_progress(self):
        p = self.backend.snapshot.player
        if not p or not p.duration_ms:
            self.bar.setValue(0)
            self.lbl_pos.setText("0:00")
            self.lbl_dur.setText("0:00")
            return
        pos = p.position_ms
        if p.status == "playing":
            pos += (time.monotonic() - p.stamp) * 1000
        pos = min(pos, p.duration_ms)
        self.bar.setValue(int(pos * 1000 / p.duration_ms))
        self.lbl_pos.setText(fmt_time(pos))
        self.lbl_dur.setText(fmt_time(p.duration_ms))

    def _vol_changed(self, v):
        self.backend.set_volume(v)

    def _cover_ready(self, key, data):
        if key == self._cover_key and data:
            p = self.backend.snapshot.player
            self.cover.set_cover(data, p.source if p else "")


class MusicTile(QWidget):
    """Grote HOME-tegel (zelfde formaat als de meters): hoes, titel/artiest en vorige/pauze/volgende."""

    def __init__(self, backend, fetcher, compact=False, parent=None):
        super().__init__(parent)
        self.backend, self.fetcher = backend, fetcher
        self._key = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        if compact:
            self._build_compact()
            return

        title = QLabel("NOW PLAYING")
        title.setObjectName("metricTitle")
        self.cover = CoverView(84)
        self.lbl_title = ElidedLabel("tileTitle")
        self.lbl_artist = ElidedLabel("tileArtist")
        self.setStyleSheet(PAGE_STYLE + f"""
            QLabel#tileTitle {{ color: {ACCENT_HI}; font-size: 20px; font-weight: 600; }}
            QLabel#tileArtist {{ color: {ACCENT_DIM}; font-size: 13px; }}""")

        text = QVBoxLayout()
        text.setSpacing(2)
        text.addStretch(1)
        text.addWidget(self.lbl_title)
        text.addWidget(self.lbl_artist)
        text.addStretch(1)
        info = QHBoxLayout()
        info.setSpacing(14)
        info.addWidget(self.cover)
        info.addLayout(text, 1)

        self.btn_prev = self._btn("⏮", backend.previous)
        self.btn_play = self._btn("▶", backend.play_pause)
        self.btn_next = self._btn("⏭", backend.next)
        ctl = QHBoxLayout()
        ctl.setSpacing(14)
        for b in (self.btn_prev, self.btn_play, self.btn_next):
            ctl.addWidget(b)
        ctl.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 12, 24, 12)
        layout.setSpacing(6)
        layout.addWidget(title)
        layout.addStretch(1)
        layout.addLayout(info)
        layout.addSpacing(8)
        layout.addLayout(ctl)

        self._wire()

    def _wire(self):
        self.fetcher.ready.connect(self._cover_ready)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self.refresh)
        self.backend.changed.connect(self._timer.start)
        self.refresh()

    def _build_compact(self):
        """Smalle balk: hoes | titel + artiest | vorige / pauze / volgende."""
        self.cover = CoverView(76)
        self.lbl_title = ElidedLabel("tileTitle")
        self.lbl_artist = ElidedLabel("tileArtist")
        self.setStyleSheet(PAGE_STYLE + f"""
            QLabel#tileTitle {{ color: {ACCENT_HI}; font-size: 20px; font-weight: 600; }}
            QLabel#tileArtist {{ color: {ACCENT_DIM}; font-size: 13px; }}""")
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addStretch(1)
        text.addWidget(self.lbl_title)
        text.addWidget(self.lbl_artist)
        text.addStretch(1)
        self.btn_prev = self._btn("⏮", self.backend.previous)
        self.btn_play = self._btn("▶", self.backend.play_pause)
        self.btn_next = self._btn("⏭", self.backend.next)
        row = QHBoxLayout(self)
        row.setContentsMargins(20, 10, 20, 10)
        row.setSpacing(14)
        row.addWidget(self.cover)
        row.addLayout(text, 1)
        for b in (self.btn_prev, self.btn_play, self.btn_next):
            row.addWidget(b)
        self._wire()

    @staticmethod
    def _btn(glyph, slot):
        b = QPushButton(glyph)
        b.setFixedSize(48, 48)
        b.setStyleSheet("min-height: 48px; max-height: 48px; border-radius: 24px; "
                        "padding: 0px; font-size: 15px;")
        b.clicked.connect(lambda: slot())
        return b

    def refresh(self):
        s = self.backend.snapshot
        p = s.player
        if p and (p.title or p.artist):
            self.lbl_title.setText(p.title or "Onbekend nummer")
            self.lbl_artist.setText(p.artist)
            self.btn_play.setText("Ⅱ" if p.status == "playing" else "▶")
            key = self.fetcher.key(p.artist, p.album, p.title)
            if key != self._key:
                self._key = key
                self.cover.set_cover(b"")
                self.fetcher.request(p.artist, p.album, p.title)
        else:
            self._key = None
            self.cover.set_cover(b"")
            connected = any(d.connected for d in s.devices)
            self.lbl_title.setText("Niets aan het afspelen" if connected else "Geen telefoon")
            self.lbl_artist.setText("Start muziek op je telefoon" if connected else "Koppel er een in MEDIA")
            self.btn_play.setText("▶")
        for b in (self.btn_prev, self.btn_play, self.btn_next):
            b.setEnabled(p is not None)

    def _cover_ready(self, key, data):
        if key == self._key and data:
            self.cover.set_cover(data)
