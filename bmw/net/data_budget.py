"""Telefoondata-budget: telt bytes per maand via /sys/class/net en sluit de telefoon af boven de limiet."""
import json
import subprocess
import time
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal

STATE_FILE = Path.home() / ".local" / "share" / "bmw-e46" / "net_usage.json"
PREFS_FILE = Path.home() / ".config" / "bmw-e46" / "net.json"
FIREWALL_HELPER = "/usr/local/sbin/bmw-phone-firewall"
MB = 1024 * 1024


def month_key(now):
    return time.strftime("%Y-%m", time.localtime(now))


def counter_delta(prev, cur):
    """Bytes erbij sinds de vorige meting. Teller lager dan eerder = interface opnieuw aangemaakt."""
    if prev is None or cur < prev:
        return cur
    return cur - prev


def desired_firewall(mode, capped):
    """'apply' = alleen de allowlist (PDOK) mag via de telefoon, 'close' = niets behalve lokaal."""
    return "apply" if mode == "small" and not capped else "close"


class Firewall:
    """Zet de nftables-regels via de helper (sudoers-regel nodig, zie scripts/net/README)."""

    def __init__(self, helper=FIREWALL_HELPER, notice=None):
        self.helper = helper
        self.notice = notice or (lambda msg: None)
        self.last = None

    def set(self, mode):
        if mode == self.last:
            return
        self.last = mode
        try:
            r = subprocess.run(["sudo", "-n", self.helper, mode], capture_output=True, text=True, timeout=15)
            if r.returncode != 0:
                self.notice(f"NET: firewall '{mode}' mislukt: {(r.stderr or r.stdout).strip()[:120]}")
        except (OSError, subprocess.SubprocessError) as e:
            self.notice(f"NET: firewall '{mode}' mislukt: {e}")

    def add_iface(self, iface):
        self._run("add-iface", iface)

    def _run(self, *args):
        try:
            subprocess.run(["sudo", "-n", self.helper, *args], capture_output=True, timeout=15)
        except (OSError, subprocess.SubprocessError):
            pass


class NullFirewall:
    last = None

    def set(self, mode):
        self.last = mode

    def add_iface(self, iface):
        pass


class DataBudget(QObject):
    usage_changed = pyqtSignal(int)     # bytes deze maand via de telefoon
    mode_changed = pyqtSignal(str)
    cap_reached = pyqtSignal()

    def __init__(self, cap_mb=20, mode="small", firewall=None, state_file=STATE_FILE,
                 prefs_file=PREFS_FILE, sys_net="/sys/class/net", clock=time.time, parent=None):
        super().__init__(parent)
        self.cap_bytes = int(cap_mb * MB)
        self.firewall = firewall or NullFirewall()
        self.state_file, self.prefs_file = Path(state_file), Path(prefs_file)
        self.sys_net, self.clock = Path(sys_net), clock
        self._data = self._load(self.state_file)
        self.mode = self._load(self.prefs_file).get("phone_data_mode", mode)
        if self.mode not in ("off", "small"):
            self.mode = "off"

    # ---------- status ----------
    @property
    def used_bytes(self):
        return int(self._data.get("months", {}).get(month_key(self.clock()), 0))

    @property
    def capped(self):
        return self.used_bytes >= self.cap_bytes

    @property
    def phone_data_allowed(self):
        return desired_firewall(self.mode, self.capped) == "apply"

    def apply(self):
        """Firewall in lijn brengen met modus + budget (veilig om vaak aan te roepen)."""
        self.firewall.set(desired_firewall(self.mode, self.capped))

    def set_mode(self, mode):
        if mode in ("off", "small") and mode != self.mode:
            self.mode = mode
            self._save(self.prefs_file, {**self._load(self.prefs_file), "phone_data_mode": mode})
            self.apply()
            self.mode_changed.emit(mode)

    # ---------- meten ----------
    def sample(self, iface):
        """Lees de tellers van een telefoon-interface en tel het verschil bij het maandtotaal."""
        try:
            stats = self.sys_net / iface / "statistics"
            cur = int((stats / "rx_bytes").read_text()) + int((stats / "tx_bytes").read_text())
        except (OSError, ValueError):
            return
        last = self._data.setdefault("last", {})
        delta = counter_delta(last.get(iface), cur)
        last[iface] = cur
        if delta:
            months = self._data.setdefault("months", {})
            key = month_key(self.clock())
            was_capped = self.capped
            months[key] = int(months.get(key, 0)) + delta
            self.usage_changed.emit(self.used_bytes)
            if self.capped and not was_capped:
                self.cap_reached.emit()
        self._save(self.state_file, self._data)
        self.apply()

    @staticmethod
    def _load(path):
        try:
            return json.loads(Path(path).read_text())
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _save(path, data):
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(json.dumps(data))
        except OSError:
            pass
