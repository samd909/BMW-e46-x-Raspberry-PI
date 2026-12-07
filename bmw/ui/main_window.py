"""Hoofdvenster van het dashboard."""
import datetime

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
from bmw.ui.media_page import MediaPage
from bmw.media.bluez import BluezBackend
from bmw.media.mock import MockBluetooth
from bmw.nav.gps import GpsService, MockGps
from bmw.net.connectivity import ConnectivityService, MockConnectivity
from bmw.net.data_budget import DataBudget, Firewall, MB
from bmw.services import Services
from bmw.ui.pages.navi_page import NaviPage
from bmw.bus.car_state import CarState, apply_frame, volume_step
from bmw.bus.kbus_messages import parse_frame
from bmw.bus.mock_car import MockCar
from bmw.ui.home_widgets import CarView, RpmGauge, VolumeOSD
from bmw.ui.media_page import MusicTile


class E46Dashboard(QMainWindow):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.port = cfg.kbus_port
        self.obd_port = cfg.obd_port
        self.baud = cfg.baud

        self.kbus = KBusManager()
        self.car = CarState()
        self.obd_unsupported = set()
        self.src = {}          # tegel -> OBD-waarde (afwijkend als de DME iets niet kent)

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

        self.mock_car = None
        if cfg.demo:
            self.mock_car = MockCar(self.kbus, self)
            self.mock_car.start()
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
        self.obd_reader.unsupported_changed.connect(self.on_obd_unsupported)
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
        self.bt.shutdown()
        self.net.shutdown()
        self.gps.stop()
        self.page_navi.shutdown()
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
        self.pill_net = QLabel()
        self.pill_net.setTextFormat(Qt.TextFormat.RichText)
        self.set_pill(self.pill_net, "NET", False, "offline")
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
        right.addWidget(self.pill_net)
        right.addWidget(self.btn_demo)
        right.addWidget(self.lbl_clock)
        header.addLayout(right, 1)

        header_box = QWidget()
        header_box.setFixedHeight(70)
        header_box.setLayout(header)
        root.addWidget(header_box)
        root.addWidget(hline())

        self.page_media = self.create_media_page()   # eerst: HOME gebruikt de Bluetooth-backend
        self.page_home = self.create_home_page()
        self.page_auto = self.create_auto_page()
        self.page_navi = self.create_navi_page()
        self.page_settings = self.create_settings_page()
        for page in (self.page_home, self.page_auto, self.page_media,
                     self.page_navi, self.page_settings):
            self.stack.addWidget(page)
        root.addWidget(self.stack, 1)
        self.osd = VolumeOSD(central)

    # --- HOME: auto, toerenteller met snelheid, kernwaarden, brandstof, buitentemperatuur, muziek ---
    def create_home_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(0)

        top = QHBoxLayout()
        top.setSpacing(0)
        self.car_view = CarView()
        self.car_view.setFixedWidth(250)
        top.addWidget(self.car_view)
        top.addWidget(vline())
        self.gauge = RpmGauge()
        top.addWidget(self.gauge, 1)
        top.addWidget(vline())
        side = QVBoxLayout()
        side.setSpacing(0)
        self.small = {}
        for i, (key, title, unit, maximum, dec) in enumerate([
                ("coolant", "COOLANT", "°C", 120, 0), ("throttle", "THROTTLE", "%", 100, 0),
                ("voltage", "VOLTAGE", "V", 16, 1)]):
            if i:
                side.addWidget(hline())
            m = Metric(title, unit, maximum=maximum, decimals=dec)
            self.small[key] = m
            side.addWidget(m, 1)
        side_box = QWidget()
        side_box.setFixedWidth(250)
        side_box.setLayout(side)
        top.addWidget(side_box)
        layout.addLayout(top, 5)

        layout.addWidget(hline())
        bottom = QHBoxLayout()
        bottom.setSpacing(0)
        for key, title, unit, maximum, dec in (("fuel", "FUEL", "%", 100, 0), ("outside", "OUTSIDE", "°C", None, 0)):
            m = Metric(title, unit, maximum=maximum, decimals=dec)
            m.setFixedWidth(200)
            self.small[key] = m
            bottom.addWidget(m)
            bottom.addWidget(vline())
        self.music_tile = MusicTile(self.bt, self.page_media.fetcher, compact=True)
        bottom.addWidget(self.music_tile, 1)
        layout.addLayout(bottom, 2)
        return page

    def on_obd_unsupported(self, names):
        """De DME kent sommige PIDs niet: tonen als N/A, en VOLTAGE vervangen door LOAD."""
        self.obd_unsupported = set(names)
        if "voltage" in names:
            self.src["voltage"] = "load"
            self.small["voltage"].configure("LOAD", "%", 100, 0)
        else:
            self.src["voltage"] = "voltage"
            self.small["voltage"].configure("VOLTAGE", "V", 16, 1)

    def update_obd_data(self, data):
        self.speed_kmh = data.get("speed")
        self.services.speed_kmh = self.speed_kmh
        self.gauge.set_values(data.get("rpm"), self.speed_kmh)
        for key, metric in self.small.items():
            if key == "outside":
                continue
            source = self.src.get(key, key)
            if source in self.obd_unsupported:
                metric.set_unavailable()
            else:
                metric.set_value(data.get(source))
        self.obd_ambient = data.get("ambient")
        self.show_outside()

    # --- auto-toestand uit de K-Bus (deuren, buitentemperatuur, MFL-volume) ---
    def process_frames(self):
        changed = False
        while not self.kbus.frame_queue.empty():
            try:
                frame = parse_frame(self.kbus.frame_queue.get_nowait())
            except ValueError:
                continue
            new = apply_frame(self.car, frame)
            if new != self.car:
                self.car, changed = new, True
            step = volume_step(frame)
            if step and self.cfg.mfl_volume:
                self.on_mfl_volume(step)
        if changed:
            self.car_view.set_state(self.car)
            self.show_outside()

    def show_outside(self):
        """Buitentemperatuur: K-Bus heeft voorrang, anders de OBD-waarde (PID 0x46)."""
        t = self.car.outside_c
        amb = getattr(self, "obd_ambient", None)
        self.small["outside"].set_value(t if t is not None else amb)

    def on_mfl_volume(self, step):
        cur = self.bt.snapshot.volume
        new = max(0, min(100, (50 if cur is None else cur) + step * self.cfg.mfl_volume_step))
        self.bt.set_volume(new)
        self.osd.show_volume(new)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "osd"):
            self.osd.reposition()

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
        cfg = self.cfg
        self.bt = MockBluetooth(self) if cfg.demo else BluezBackend(
            cfg.bt_name, cfg.bt_auto_connect, cfg.bt_tether and cfg.phone_data_mode != "off", self)
        self.bt.notice.connect(self.append_log)
        # netwerk + telefoondata-budget
        if cfg.demo:
            self.net = MockConnectivity(self)
            firewall = None
        else:
            self.net = ConnectivityService(cfg.home_wifi_ssid, cfg.phone_hotspot_ssid, self)
            firewall = Firewall(notice=self.append_log)
        self.net.notice.connect(self.append_log)
        self.budget = DataBudget(cfg.monthly_cap_mb, cfg.phone_data_mode, firewall, parent=self)
        self.budget.cap_reached.connect(lambda: self.append_log("NET: maandlimiet telefoondata bereikt, telefoon afgesloten"))
        self.net.state_changed.connect(self.on_net_state)
        self.services = Services(cfg, self.kbus, self.bt, self.net, self.budget)

        page = MediaPage(self.bt, cfg.cover_art_online)
        # hoezen alleen via thuis-wifi (of cache), nooit via de telefoon
        page.fetcher.allow_online = lambda: self.net.state.big_downloads_ok
        self.bt.start()
        self.net.start()
        self.budget.apply()
        self.net_timer = QTimer(self)
        self.net_timer.timeout.connect(self.sample_budget)
        self.net_timer.start(10000)
        return page

    # --- NAVI ---
    def create_navi_page(self):
        self.gps = MockGps(parent=self) if self.cfg.demo else GpsService(self.cfg.gpsd_host, self.cfg.gpsd_port, self)
        page = NaviPage(self.services, self.gps)
        self.gps.start()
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

        left.addSpacing(10)
        left.addWidget(heading("TELEFOONDATA"))
        self.btn_phone_data = QPushButton("", clicked=self.toggle_phone_data)
        left.addWidget(self.btn_phone_data)
        self.lbl_usage = QLabel("")
        self.lbl_usage.setObjectName("muted")
        left.addWidget(self.lbl_usage)
        if self.cfg.demo:
            left.addWidget(QPushButton("NET WISSELEN (DEMO)", clicked=lambda: self.net.cycle()))
        self.refresh_phone_data()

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
        for line in getattr(self, "_early_log", []):
            self.log_widget.append(line)
        right.addWidget(self.log_widget, 1)
        layout.addLayout(right, 3)
        return page

    # --- NETWERK / TELEFOONDATA ---
    KIND_NAMES = {"none": "offline", "phone_bt": "Telefoon (BT)", "phone_wifi": "Telefoon (wifi)",
                  "home_wifi": "Thuis-wifi", "other": "Netwerk"}

    def on_net_state(self, st):
        text = self.KIND_NAMES.get(st.kind, st.kind) + ("" if st.online or st.kind == "none" else " (geen internet)")
        if st.is_phone:
            text += f" • {self.budget.used_bytes / MB:.1f} MB deze maand"
        self.set_pill(self.pill_net, "NET", st.online, text)
        self.sample_budget()

    def sample_budget(self):
        st = self.net.state
        if st.is_phone and st.iface:
            self.budget.sample(st.iface)
            self.on_net_pill_refresh()
        self.refresh_phone_data()

    def on_net_pill_refresh(self):
        st = self.net.state
        if st.is_phone:
            self.pill_net.setToolTip(f"NET: {self.KIND_NAMES[st.kind]} • {self.budget.used_bytes / MB:.1f} MB deze maand")

    def toggle_phone_data(self):
        self.budget.set_mode("off" if self.budget.mode == "small" else "small")
        self.refresh_phone_data()

    def refresh_phone_data(self):
        if not hasattr(self, "btn_phone_data"):
            return
        b = self.budget
        self.btn_phone_data.setText("TELEFOONDATA: ALLEEN ZOEKEN" if b.mode == "small" else "TELEFOONDATA: UIT")
        note = "  • limiet bereikt, afgesloten" if b.capped else ""
        self.lbl_usage.setText(f"{b.used_bytes / MB:.1f} van {b.cap_bytes / MB:.0f} MB deze maand{note}")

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
        self.process_frames()
        while not self.kbus.rx_queue.empty():
            item = self.kbus.rx_queue.get_nowait()
            self.append_log(item)

    def append_log(self, text):
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        line = f"{timestamp} {text}"
        if getattr(self, "log_widget", None) is None:     # SETTINGS-pagina bestaat nog niet: bewaren
            self._early_log = getattr(self, "_early_log", []) + [line]
            return
        self.log_widget.append(line)

    def update_clock(self):
        self.lbl_clock.setText(datetime.datetime.now().strftime("%H:%M"))
