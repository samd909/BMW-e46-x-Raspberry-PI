#!/usr/bin/env python3
import sys
import argparse
import datetime
import shutil
import subprocess
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QStackedWidget,
    QLineEdit, QTextEdit, QSlider, QCheckBox, QMessageBox, QFrame,
    QProgressBar, QSizePolicy, QButtonGroup
)

from kbus_backend import KBusManager, GROUPS
from mev9_reader import MEV9Reader

TARGET_W, TARGET_H = 1024, 600

# E46 instrument-cluster lighting: red-orange on pure black
ACCENT = "#FF4A1C"      # main red-orange
ACCENT_HI = "#FF6A3D"   # hover / highlights
ACCENT_DIM = "#8A2A12"  # labels, secondary text
LINE = "#2B1610"        # hairlines and outlines
BG = "#000000"

STYLE = f"""
QMainWindow, QWidget {{
    background-color: {BG};
    color: {ACCENT};
    font-family: 'Segoe UI', 'DejaVu Sans', Arial, sans-serif;
}}
QLabel {{ background: transparent; }}

/* ---- buttons: outline only ---- */
QPushButton {{
    background-color: transparent;
    color: {ACCENT};
    border: 1px solid {LINE};
    border-radius: 10px;
    padding: 6px 14px;
    min-height: 40px;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QPushButton:hover {{ border-color: {ACCENT}; color: {ACCENT_HI}; }}
QPushButton:pressed {{ background-color: {ACCENT}; color: {BG}; border-color: {ACCENT}; }}
QPushButton[class="primary"] {{
    background-color: {ACCENT};
    color: {BG};
    border: none;
}}
QPushButton[class="primary"]:hover {{ background-color: {ACCENT_HI}; color: {BG}; }}

/* ---- top navigation ---- */
QPushButton#navBtn {{
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0px;
    color: {ACCENT_DIM};
    font-size: 13px;
    letter-spacing: 2px;
}}
QPushButton#navBtn:hover {{ color: {ACCENT_HI}; }}
QPushButton#navBtn:checked {{ color: {ACCENT}; border-bottom: 2px solid {ACCENT}; }}

/* ---- play button ---- */
QPushButton#playBtn {{
    background-color: {ACCENT};
    color: {BG};
    border: none;
    border-radius: 44px;
    font-size: 32px;
    padding: 0px;
}}
QPushButton#playBtn:pressed {{ background-color: {ACCENT_HI}; }}

/* ---- dividers ---- */
QFrame#hline {{ background-color: {LINE}; border: none; max-height: 1px; min-height: 1px; }}
QFrame#vline {{ background-color: {LINE}; border: none; max-width: 1px; min-width: 1px; }}

/* ---- metrics ---- */
QLabel#metricTitle {{
    color: {ACCENT_DIM};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 3px;
}}
QLabel#metricValueLg {{ color: {ACCENT}; font-size: 76px; font-weight: 300; }}
QLabel#metricValueSm {{ color: {ACCENT}; font-size: 38px; font-weight: 300; }}
QLabel#metricUnit {{
    color: {ACCENT_DIM};
    font-size: 13px;
    font-weight: 700;
    padding-bottom: 10px;
}}
QProgressBar {{
    background-color: #151515;
    border: none;
    border-radius: 2px;
    min-height: 4px;
    max-height: 4px;
}}
QProgressBar::chunk {{ background-color: {ACCENT}; border-radius: 2px; }}

/* ---- text ---- */
QLabel#heading {{
    color: {ACCENT_DIM};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 3px;
}}
QLabel#bigTitle {{ color: {ACCENT}; font-size: 22px; font-weight: 300; letter-spacing: 3px; }}
QLabel#muted {{ color: {ACCENT_DIM}; font-size: 12px; letter-spacing: 1px; }}

/* ---- inputs ---- */
QLineEdit {{
    background-color: {BG};
    color: {ACCENT_HI};
    border: 1px solid {LINE};
    border-radius: 8px;
    padding: 8px;
    font-size: 13px;
    selection-background-color: {ACCENT};
    selection-color: {BG};
}}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QTextEdit {{
    background-color: {BG};
    color: {ACCENT_DIM};
    border: 1px solid {LINE};
    border-radius: 8px;
    font-family: Consolas, monospace;
    font-size: 11px;
}}
QSlider::groove:horizontal {{ height: 4px; background: #1A1A1A; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: {ACCENT_HI};
    width: 26px;
    margin: -11px 0;
    border-radius: 13px;
}}
QCheckBox {{
    color: {ACCENT};
    spacing: 12px;
    font-weight: 700;
    font-size: 12px;
    letter-spacing: 1px;
}}
QCheckBox::indicator {{
    width: 22px;
    height: 22px;
    border: 1px solid {ACCENT_DIM};
    border-radius: 6px;
    background: {BG};
}}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
"""


def hline():
    f = QFrame()
    f.setObjectName("hline")
    return f


def vline():
    f = QFrame()
    f.setObjectName("vline")
    return f


def heading(text):
    lbl = QLabel(text)
    lbl.setObjectName("heading")
    return lbl


class Metric(QWidget):
    """One clean reading: small label, big number, unit. Optional thin bar."""

    def __init__(self, title, unit, large=False, maximum=None, decimals=0, parent=None):
        super().__init__(parent)
        self.maximum = maximum
        self.decimals = decimals
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.title = QLabel(title)
        self.title.setObjectName("metricTitle")

        self.value = QLabel("--")
        self.value.setObjectName("metricValueLg" if large else "metricValueSm")

        self.unit = QLabel(unit)
        self.unit.setObjectName("metricUnit")

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self.value, alignment=Qt.AlignmentFlag.AlignBottom)
        row.addWidget(self.unit, alignment=Qt.AlignmentFlag.AlignBottom)
        row.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 12, 24, 12)
        layout.setSpacing(6)
        layout.addWidget(self.title)
        layout.addStretch(1)
        layout.addLayout(row)

        self.bar = None
        if maximum:
            self.bar = QProgressBar()
            self.bar.setRange(0, maximum)
            self.bar.setValue(0)
            self.bar.setTextVisible(False)
            layout.addWidget(self.bar)

    def set_value(self, value):
        if value is None:
            self.value.setText("--")
            if self.bar:
                self.bar.setValue(0)
            return
        if self.maximum:
            value = max(0, min(self.maximum, value))
            self.bar.setValue(int(value))
        self.value.setText(f"{value:,.{self.decimals}f}")


class Communicator(QObject):
    log_signal = pyqtSignal(str)


class E46Dashboard(QMainWindow):
    def __init__(self, port, obd_port, baud):
        super().__init__()
        self.port = port
        self.obd_port = obd_port
        self.baud = baud

        self.kbus = KBusManager()
        self.comm = Communicator()
        self.comm.log_signal.connect(self.append_log)

        self.playing = False
        self.volume_val = 55
        self.live_tx = False

        self.setWindowTitle("BMW E46 Dashboard")
        self.setStyleSheet(STYLE)

        self.init_ui()
        self.apply_window_mode()

        # Start de MEV9 reader voor de OBD2 motor data
        self.obd_reader = MEV9Reader(port=self.obd_port, parent=self)
        self.obd_reader.data_received.connect(self.update_obd_data)
        self.obd_reader.start()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_queue)
        self.timer.start(100)

        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start(1000)
        self.update_clock()

    def apply_window_mode(self):
        # Fullscreen only on screens of 1024x600 or smaller (the car display);
        # on bigger screens open a normal 1024x600 window.
        screen = QApplication.primaryScreen().geometry()
        if screen.width() <= TARGET_W and screen.height() <= TARGET_H:
            self.showFullScreen()
        else:
            self.resize(TARGET_W, TARGET_H)
            self.show()

    # --- FRAME: header + pages ---
    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header: brand | tabs | clock
        header = QHBoxLayout()
        header.setContentsMargins(28, 8, 28, 0)

        brand = QLabel("BMW  E46")
        brand.setStyleSheet(f"color: {ACCENT}; font-size: 20px; font-weight: 700; letter-spacing: 4px;")
        header.addWidget(brand, 1, Qt.AlignmentFlag.AlignVCenter)

        nav = QHBoxLayout()
        nav.setSpacing(4)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        names = ["HOME", "AUTO", "MEDIA", "NAVI", "SETTINGS"]
        self.stack = QStackedWidget()
        for i, name in enumerate(names):
            btn = QPushButton(name)
            btn.setObjectName("navBtn")
            btn.setCheckable(True)
            btn.setChecked(i == 0)
            btn.setFixedSize(106, 52)
            btn.clicked.connect(lambda _, idx=i: self.stack.setCurrentIndex(idx))
            self.nav_group.addButton(btn)
            nav.addWidget(btn)
        header.addLayout(nav)

        self.lbl_clock = QLabel("--:--")
        self.lbl_clock.setStyleSheet(f"color: {ACCENT}; font-size: 26px; font-weight: 300; letter-spacing: 2px;")
        self.lbl_clock.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.lbl_clock, 1, Qt.AlignmentFlag.AlignVCenter)

        header_box = QWidget()
        header_box.setFixedHeight(70)
        header_box.setLayout(header)
        root.addWidget(header_box)
        root.addWidget(hline())

        self.page_home = self.create_home_page()
        self.page_auto = self.create_auto_page()
        self.page_media = self.create_media_page()
        self.page_navi = self.create_navi_page()
        self.page_settings = self.create_settings_page()
        for page in (self.page_home, self.page_auto, self.page_media,
                     self.page_navi, self.page_settings):
            self.stack.addWidget(page)
        root.addWidget(self.stack, 1)

    # --- HOME: live engine data, nothing else ---
    def create_home_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 0, 8, 8)
        layout.setSpacing(0)

        hero = QHBoxLayout()
        hero.setSpacing(0)
        self.rpm_slider = Metric("ENGINE SPEED", "RPM", large=True, maximum=6800, decimals=0)
        self.throttle_slider = Metric("THROTTLE", "%", large=True, maximum=100, decimals=0)
        self.coolant_slider = Metric("COOLANT", "°C", large=True, maximum=120, decimals=0)
        hero.addWidget(self.rpm_slider, 1)
        hero.addWidget(vline())
        hero.addWidget(self.throttle_slider, 1)
        hero.addWidget(vline())
        hero.addWidget(self.coolant_slider, 1)
        layout.addLayout(hero, 3)

        layout.addWidget(hline())

        row = QHBoxLayout()
        row.setSpacing(0)
        self.card_intake = Metric("INTAKE", "°C", decimals=0)
        self.card_maf = Metric("AIRFLOW", "g/s", decimals=1)
        self.card_timing = Metric("IGNITION", "°", decimals=1)
        self.card_load = Metric("LOAD", "%", decimals=0)
        cards = (self.card_intake, self.card_maf, self.card_timing, self.card_load)
        for i, card in enumerate(cards):
            if i:
                row.addWidget(vline())
            row.addWidget(card, 1)
        layout.addLayout(row, 2)
        return page

    def update_obd_data(self, data):
        self.rpm_slider.set_value(data.get("rpm"))
        self.throttle_slider.set_value(data.get("throttle"))
        self.coolant_slider.set_value(data.get("coolant"))
        self.card_intake.set_value(data.get("intake"))
        self.card_maf.set_value(data.get("maf"))
        self.card_timing.set_value(data.get("timing"))
        self.card_load.set_value(data.get("load"))

    # --- AUTO: one column per group, no boxes ---
    def create_auto_page(self):
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(20)

        for group_name, cmds in GROUPS.items():
            col = QVBoxLayout()
            col.setSpacing(10)
            col.addWidget(heading(group_name.upper()))
            for name, payload, risk in cmds:
                btn = QPushButton(name)
                btn.clicked.connect(lambda checked, n=name, p=payload, r=risk: self.send_cmd(n, p, r))
                col.addWidget(btn)
            col.addStretch(1)
            layout.addLayout(col, 1)
        return page

    # --- MEDIA ---
    def create_media_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(120, 20, 120, 20)
        layout.setSpacing(16)
        layout.addStretch(1)

        title = QLabel("AUDIO")
        title.setObjectName("bigTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        self.lbl_play_status = QLabel("Gepauzeerd")
        self.lbl_play_status.setObjectName("muted")
        self.lbl_play_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.lbl_play_status)

        self.btn_play = QPushButton("▶")
        self.btn_play.setObjectName("playBtn")
        self.btn_play.setFixedSize(88, 88)
        self.btn_play.clicked.connect(self.toggle_play)
        layout.addWidget(self.btn_play, alignment=Qt.AlignmentFlag.AlignCenter)

        vol = QHBoxLayout()
        vol.setSpacing(16)
        vol.addWidget(heading("VOLUME"))
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, 100)
        slider.setValue(self.volume_val)
        slider.valueChanged.connect(lambda v: setattr(self, 'volume_val', v))
        vol.addWidget(slider, 1)
        layout.addSpacing(10)
        layout.addLayout(vol)
        layout.addStretch(1)
        return page

    # --- NAVI ---
    def create_navi_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(220, 20, 220, 20)
        layout.setSpacing(16)
        layout.addStretch(1)

        title = QLabel("NAVIGATIE")
        title.setObjectName("bigTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        sub = QLabel("Google Maps • volledig scherm")
        sub.setObjectName("muted")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(sub)

        btn = QPushButton("OPEN GOOGLE MAPS")
        btn.setProperty("class", "primary")
        btn.setFixedHeight(64)
        btn.clicked.connect(self.start_maps)
        layout.addSpacing(10)
        layout.addWidget(btn)
        layout.addStretch(1)
        return page

    # --- SETTINGS ---
    def create_settings_page(self):
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(36)

        left = QVBoxLayout()
        left.setSpacing(8)
        left.addWidget(heading("K-BUS POORT"))
        self.port_input = QLineEdit(self.port)
        left.addWidget(self.port_input)

        left.addSpacing(6)
        left.addWidget(heading("OBD2 POORT"))
        self.obd_port_input = QLineEdit(self.obd_port)
        left.addWidget(self.obd_port_input)

        left.addSpacing(10)
        self.btn_connect = QPushButton("K-BUS VERBINDEN / VERBREKEN", clicked=self.toggle_serial)
        left.addWidget(self.btn_connect)

        left.addSpacing(6)
        self.chk_live = QCheckBox("LIVE K-BUS TX TOESTAAN")
        self.chk_live.toggled.connect(lambda on: setattr(self, 'live_tx', on))
        left.addWidget(self.chk_live)

        left.addStretch(1)
        info = QLabel("N46B20A  •  Bosch MEV9")
        info.setObjectName("muted")
        left.addWidget(info)
        layout.addLayout(left, 2)

        right = QVBoxLayout()
        right.setSpacing(8)
        right.addWidget(heading("LOG"))
        self.log_widget = QTextEdit()
        self.log_widget.setReadOnly(True)
        right.addWidget(self.log_widget, 1)
        layout.addLayout(right, 3)
        return page

    # --- LOGICA ---
    def send_cmd(self, name, payload, risk='normal'):
        if risk in ('pinch', 'lock', 'motion'):
            dlg = QMessageBox(self)
            dlg.setWindowTitle("Veiligheidswaarschuwing")
            dlg.setText(f"Alleen bedienen terwijl de auto stilstaat.\n\n{name} uitvoeren?")
            dlg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if dlg.exec() != QMessageBox.StandardButton.Yes:
                return

        repeats = 2 if 'RAAM' in name.upper() else 1
        success, msg = self.kbus.send(payload, live=self.live_tx, repeat=repeats)
        self.append_log(msg)

    def toggle_serial(self):
        if self.kbus.ser:
            self.kbus.close()
            self.append_log("K-Bus verbroken.")
        else:
            try:
                port = self.port_input.text()
                self.kbus.connect(port, self.baud)
                self.append_log(f"K-Bus verbonden: {port}")
            except Exception as e:
                QMessageBox.critical(self, "Fout", str(e))

    def poll_queue(self):
        while not self.kbus.rx_queue.empty():
            item = self.kbus.rx_queue.get_nowait()
            self.append_log(item)

    def append_log(self, text):
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_widget.append(f"{timestamp} {text}")

    def update_clock(self):
        self.lbl_clock.setText(datetime.datetime.now().strftime("%H:%M"))

    def toggle_play(self):
        self.playing = not self.playing
        self.btn_play.setText("Ⅱ" if self.playing else "▶")
        self.lbl_play_status.setText("Speelt" if self.playing else "Gepauzeerd")

    def start_maps(self):
        url = 'https://www.google.com/maps'
        browser = next((shutil.which(n) for n in ('chromium-browser', 'chromium', 'google-chrome') if shutil.which(n)), None)
        if browser:
            subprocess.Popen([browser, '--kiosk', '--new-window', url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.append_log("Google Maps geopend in kiosk")
        else:
            import webbrowser
            webbrowser.open(url)
            self.append_log("Google Maps geopend in browser")


if __name__ == '__main__':
    ap = argparse.ArgumentParser()

    ap.add_argument(
        '--port',
        default='/dev/bmw-ibus',
        help='K-Bus serial port (default: /dev/bmw-ibus)'
    )

    ap.add_argument(
        '--obd-port',
        default='/dev/bmw-obd',
        help='OBD2 MEV9 serial port (default: /dev/bmw-obd)'
    )

    ap.add_argument(
        '--baud',
        type=int,
        default=9600,
        help='Serial baud rate (default: 9600)'
    )

    args = ap.parse_args()

    app = QApplication(sys.argv)
    dash = E46Dashboard(args.port, args.obd_port, args.baud)
    sys.exit(app.exec())
