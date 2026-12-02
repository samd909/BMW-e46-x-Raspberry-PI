"""Hoofdvenster van het dashboard."""
import datetime
import shutil
import subprocess

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QStackedWidget,
    QLineEdit, QTextEdit, QSlider, QCheckBox, QMessageBox, QButtonGroup
)

from bmw.bus.kbus import KBusManager, GROUPS
from bmw.obd.mev9 import MEV9Reader
from bmw.obd.mock import MockReader
from bmw.safety import block_reason, DANGEROUS_RISKS
from bmw.ui.theme import STYLE, ACCENT, ACCENT_DIM
from bmw.ui.widgets import Metric, hline, vline, heading


class E46Dashboard(QMainWindow):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.port = cfg.kbus_port
        self.obd_port = cfg.obd_port
        self.baud = cfg.baud

        self.kbus = KBusManager()

        self.playing = False
        self.volume_val = 55
        self.live_tx = cfg.live_tx  # standaard False: nooit automatisch sturen

        self.setWindowTitle("BMW E46 Dashboard")
        self.setStyleSheet(STYLE)

        self.init_ui()
        self.apply_window_mode()

        # Motordata: echte MEV9 reader, of nepdata in demo-modus
        self.speed_kmh = None   # laatste bekende snelheid (None = onbekend/stale)
        self.obd_reader = None
        self.demo = None
        self.btn_demo.blockSignals(True)
        self.btn_demo.setChecked(cfg.demo)
        self.btn_demo.blockSignals(False)
        self.start_reader(demo=cfg.demo)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_queue)
        self.timer.start(100)

        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start(1000)
        self.update_clock()

    def apply_window_mode(self):
        # Fullscreen only on screens of 1024x600 or smaller (the car display);
        # on bigger screens open a normal window of that size.
        w, h = self.cfg.width, self.cfg.height
        screen = QApplication.primaryScreen().geometry()
        if screen.width() <= w and screen.height() <= h:
            self.showFullScreen()
        else:
            self.resize(w, h)
            self.show()

    # --- motordata-bron (echt of demo) ---
    def start_reader(self, demo):
        if self.obd_reader is not None:
            self.obd_reader.stop()
            self.obd_reader.deleteLater()
        self.demo = demo
        self.speed_kmh = None
        self.update_obd_data({})
        if demo:
            self.obd_reader = MockReader(parent=self)
            self.append_log("DEMO: nepdata, geen hardware nodig")
        else:
            self.obd_reader = MEV9Reader(port=self.obd_port, parent=self)
        self.obd_reader.data_received.connect(self.update_obd_data)
        self.obd_reader.error_received.connect(self.on_obd_error)
        self.obd_reader.status_changed.connect(self.on_obd_status)
        self.obd_reader.start()

    def set_demo(self, on):
        if on != self.demo:
            self.start_reader(demo=on)

    def restart_obd(self):
        """OBD-poort in SETTINGS gewijzigd: reader opnieuw starten."""
        new_port = self.obd_port_input.text().strip()
        if new_port and new_port != self.obd_port:
            self.obd_port = new_port
            if not self.demo:
                self.append_log(f"OBD-poort gewijzigd: {new_port}")
                self.start_reader(demo=False)

    def on_obd_error(self, message):
        self.append_log(f"OBD: {message}")

    def on_obd_status(self, status):
        self.set_pill(self.pill_obd, "OBD", status in ("ONLINE", "DEMO"), status)

    def refresh_kbus_status(self):
        state = self.kbus.state
        self.set_pill(self.pill_kbus, "K-BUS", state == "ONLINE", state)

    @staticmethod
    def set_pill(label, name, online, detail):
        color = ACCENT if online else ACCENT_DIM
        label.setText(f'<span style="color:{color}; font-size:14px;">&#9679;</span>&nbsp;{name}')
        label.setStyleSheet(f"color: {color}; font-size: 11px; font-weight: 700; letter-spacing: 2px;")
        label.setToolTip(f"{name}: {detail}")

    def closeEvent(self, event):
        self.obd_reader.stop()
        self.kbus.shutdown()
        event.accept()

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

        self.pill_kbus = QLabel()
        self.pill_obd = QLabel()
        self.pill_kbus.setTextFormat(Qt.TextFormat.RichText)
        self.pill_obd.setTextFormat(Qt.TextFormat.RichText)
        self.set_pill(self.pill_kbus, "K-BUS", False, "OFF")
        self.set_pill(self.pill_obd, "OBD", False, "OFFLINE")

        self.btn_demo = QPushButton("DEMO")
        self.btn_demo.setObjectName("demoBtn")
        self.btn_demo.setCheckable(True)
        self.btn_demo.setFixedSize(76, 36)
        self.btn_demo.setToolTip("Toon nepdata om het dashboard te bekijken zonder auto")
        self.btn_demo.toggled.connect(self.set_demo)

        self.lbl_clock = QLabel("--:--")
        self.lbl_clock.setStyleSheet(f"color: {ACCENT}; font-size: 26px; font-weight: 300; letter-spacing: 2px;")
        self.lbl_clock.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        right = QHBoxLayout()
        right.setSpacing(16)
        right.addStretch(1)
        right.addWidget(self.pill_kbus)
        right.addWidget(self.pill_obd)
        right.addWidget(self.btn_demo)
        right.addWidget(self.lbl_clock)
        header.addLayout(right, 1)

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

        self.small = {}
        rows = [
            [("intake", "INTAKE", "°C", 0), ("maf", "AIRFLOW", "g/s", 1),
             ("timing", "IGNITION", "°", 1), ("load", "LOAD", "%", 0)],
            [("speed", "SPEED", "km/h", 0), ("voltage", "VOLTAGE", "V", 1),
             ("stft", "FUEL TRIM S", "%", 1), ("ltft", "FUEL TRIM L", "%", 1)],
        ]
        for spec in rows:
            layout.addWidget(hline())
            row = QHBoxLayout()
            row.setSpacing(0)
            for i, (key, title, unit, dec) in enumerate(spec):
                if i:
                    row.addWidget(vline())
                m = Metric(title, unit, decimals=dec)
                self.small[key] = m
                row.addWidget(m, 1)
            layout.addLayout(row, 2)
        return page

    def update_obd_data(self, data):
        self.speed_kmh = data.get("speed")
        self.rpm_slider.set_value(data.get("rpm"))
        self.throttle_slider.set_value(data.get("throttle"))
        self.coolant_slider.set_value(data.get("coolant"))
        for key, metric in self.small.items():
            metric.set_value(data.get(key))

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
        self.obd_port_input.editingFinished.connect(self.restart_obd)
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
        reason = block_reason(risk, self.speed_kmh, self.live_tx)
        if reason:
            self.append_log(f"GEBLOKKEERD {name}: {reason}")
            self.show_notice("Geblokkeerd", f"{name}\n\n{reason}")
            return
        if risk in DANGEROUS_RISKS:
            self.confirm(f"Alleen bedienen terwijl de auto stilstaat.\n\n{name} uitvoeren?",
                         lambda: self.do_send(name, payload))
        else:
            self.do_send(name, payload)

    def do_send(self, name, payload):
        repeats = 2 if 'RAAM' in name.upper() else 1   # TODO: herhaling per commando i.p.v. op naam
        success, msg = self.kbus.send(payload, live=self.live_tx, repeat=repeats)
        self.append_log(msg)

    def confirm(self, text, on_yes):
        """Niet-blokkerende ja/nee: de UI en de klok blijven doorlopen."""
        dlg = QMessageBox(self)
        dlg.setWindowTitle("Veiligheidswaarschuwing")
        dlg.setText(text)
        dlg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dlg.finished.connect(lambda r: on_yes() if r == QMessageBox.StandardButton.Yes else None)
        dlg.open()

    def show_notice(self, title, text):
        dlg = QMessageBox(self)
        dlg.setWindowTitle(title)
        dlg.setText(text)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dlg.open()

    def toggle_serial(self):
        if self.kbus.active:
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
        self.refresh_kbus_status()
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
