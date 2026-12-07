"""NAVI-tab: offline kaart + eigen positie. Zonder kaartdata een nette placeholder."""
import datetime

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QWidget, QLabel, QPushButton, QStackedLayout, QVBoxLayout

from bmw.nav.mapdata import find_pmtiles
from bmw.ui.theme import ACCENT, ACCENT_DIM, BG, LINE
from bmw.ui.nav.map_view import HAVE_WEBENGINE

if HAVE_WEBENGINE:
    from bmw.ui.nav.map_view import MapView

BTN = 56


class NaviPage(QWidget):
    def __init__(self, services, gps, parent=None):
        super().__init__(parent)
        self.sv, self.gps = services, gps
        self.cfg = services.cfg
        self.map = None
        self._pmtiles = False       # False = nog niet gekeken (None = geen kaart)
        self._has_fix = False
        self._last = None
        self.heading_up = True
        self.follow = True

        self.placeholder = self._build_placeholder()
        self.stack = QStackedLayout(self)
        self.stack.setStackingMode(QStackedLayout.StackingMode.StackOne)
        self.stack.addWidget(self.placeholder)

        gps.position.connect(self._on_position)
        gps.fix_changed.connect(self._on_fix)
        self.reload_timer = QTimer(self)             # kaart komt er later bij (update/kopie): zelf oppikken
        self.reload_timer.timeout.connect(self.check_map)
        self.reload_timer.start(5000)
        self.check_map()

    # ---------- placeholder ----------
    def _build_placeholder(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addStretch(1)
        self.ph_title = QLabel("KAART NOG NIET GEÏNSTALLEERD")
        self.ph_title.setObjectName("bigTitle")
        self.ph_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ph_sub = QLabel("")
        self.ph_sub.setObjectName("muted")
        self.ph_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ph_sub.setWordWrap(True)
        lay.addWidget(self.ph_title)
        lay.addWidget(self.ph_sub)
        lay.addStretch(1)
        return w

    def _placeholder(self, title, sub):
        self.ph_title.setText(title)
        self.ph_sub.setText(sub)
        self.stack.setCurrentWidget(self.placeholder)

    # ---------- kaart laden ----------
    def check_map(self):
        if not HAVE_WEBENGINE:
            self._placeholder("KAART NIET BESCHIKBAAR", "PyQt6-WebEngine ontbreekt "
                              "(pip install PyQt6-WebEngine, op de Pi: apt install python3-pyqt6.qtwebengine)")
            return
        pm = find_pmtiles(self.cfg.data_dir)
        if pm == self._pmtiles:
            return
        self._pmtiles = pm
        if pm is None:
            self._placeholder("KAART NOG NIET GEÏNSTALLEERD",
                              f"Zet een kaart in {self.cfg.data_dir}/mapdata/current/ (bv. nl.pmtiles). "
                              "Zie docs/navigatie.md")
            return
        if self.map is None:
            self._build_map()
        self.map.load_map(pm.name, night=self._is_night())

    def _build_map(self):
        host = QWidget()
        self.map = MapView(self.cfg.data_dir, host)
        self.map.follow_changed.connect(self._on_follow)
        self.map.ready.connect(self._push_last)
        self.map.map_error.connect(lambda m: self.sv.bt.notice.emit(f"Kaart: {m}"))
        self.map_host = host
        self.stack.addWidget(host)
        self.map.setParent(host)
        self.map.setGeometry(0, 0, self.width(), self.height())

        self.lbl_status = QLabel("", host)
        self.lbl_status.setStyleSheet(f"color: {ACCENT}; background: rgba(0,0,0,170); padding: 6px 12px; "
                                      "border-radius: 8px; font-size: 14px; font-weight: 700; letter-spacing: 2px;")
        self.btn_zin = self._btn(host, "+", lambda: self.map.zoom_by(1))
        self.btn_zout = self._btn(host, "−", lambda: self.map.zoom_by(-1))
        self.btn_follow = self._btn(host, "◎", lambda: self.map.set_follow(True))
        self.btn_rot = self._btn(host, "↑", self._toggle_heading)
        self.btn_follow.setVisible(False)       # alleen zichtbaar na los-slepen
        self.stack.setCurrentWidget(host)
        self._layout_overlay()
        self._update_status()

    def _btn(self, parent, text, slot):
        b = QPushButton(text, parent)
        b.setFixedSize(BTN, BTN)
        b.setStyleSheet(f"background: rgba(0,0,0,200); color: {ACCENT}; border: 1px solid {LINE}; "
                        "border-radius: 28px; font-size: 22px; padding: 0px; min-height: 0px;")
        b.clicked.connect(lambda: slot())
        return b

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._layout_overlay()

    def _layout_overlay(self):
        if self.map is None:
            return
        w, h = self.width(), self.height()
        self.map.setGeometry(0, 0, w, h)
        self.lbl_status.move(16, 14)
        self.btn_zin.move(w - BTN - 16, 14)
        self.btn_zout.move(w - BTN - 16, 14 + BTN + 10)
        self.btn_rot.move(w - BTN - 16, h - 2 * BTN - 26)
        self.btn_follow.move(w - BTN - 16, h - BTN - 16)
        for b in (self.lbl_status, self.btn_zin, self.btn_zout, self.btn_rot, self.btn_follow):
            b.raise_()

    # ---------- events ----------
    @staticmethod
    def _is_night():
        h = datetime.datetime.now().hour
        return h < 7 or h >= 19

    def _on_position(self, pos):
        self._last = pos
        if self.map:
            self.map.set_position(pos.lat, pos.lon, pos.heading, pos.speed_kmh)
            self._update_status()

    def _push_last(self):
        if self._last:
            self._on_position(self._last)

    def _on_fix(self, fix):
        self._has_fix = fix
        self._update_status()

    def _on_follow(self, on):
        self.follow = on
        if self.map:
            self.btn_follow.setVisible(not on)

    def _toggle_heading(self):
        self.heading_up = not self.heading_up
        self.btn_rot.setText("↑" if self.heading_up else "N")
        self.map.set_heading_up(self.heading_up)

    def _update_status(self):
        if self.map is None:
            return
        if not self._has_fix or self._last is None:
            self.lbl_status.setText("GEEN GPS-FIX")
            self.lbl_status.setStyleSheet(self.lbl_status.styleSheet().replace(ACCENT, ACCENT_DIM, 1))
        else:
            self.lbl_status.setStyleSheet(self.lbl_status.styleSheet().replace(ACCENT_DIM, ACCENT, 1))
            self.lbl_status.setText(f"{self._last.speed_kmh:.0f} KM/H")

    def shutdown(self):
        if self.map:
            self.map.shutdown()
