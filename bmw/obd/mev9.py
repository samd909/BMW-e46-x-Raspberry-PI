"""BMW E46 N46B20A / MEV9 live-data reader (KWP2000 / K-line, 9600 baud 8E1).

TODO verifiëren in de auto: het frameformaat (B8 12 F1 ...), de echo van de adapter en of de
MEV9 standaard Mode 01 PIDs op deze manier beantwoordt. Zie PLAN_MEDIA_NAVIGATIE.md.

Gedrag:
  * PIDs hebben prioriteit: snelle (rpm, gas) elke ronde, middel elke 3e, trage elke 10e.
  * Waarden ouder dan MAX_AGE worden als None (stale) doorgegeven, dus de UI toont '--'.
  * Antwoordt de DME niet, dan stopt een ronde snel (geen 4 s wachten) en wordt er rustig
    gepolst tot er weer antwoord komt.
  * Valt de USB-kabel weg, dan wordt de poort automatisch opnieuw geopend.
"""
import time

try:
    import serial
except ImportError:  # pyserial ontbreekt: app start wel, reader meldt een fout
    serial = None

from PyQt6.QtCore import QThread, pyqtSignal

DME = 0x12
TESTER = 0xF1


def xor_checksum(data):
    checksum = 0
    for byte in data:
        checksum ^= byte
    return checksum


def build_frame(payload, dest=DME, source=TESTER):
    """B8 DEST SOURCE LENGTH PAYLOAD CHECKSUM"""
    frame = bytearray([0xB8, dest, source, len(payload)])
    frame.extend(payload)
    frame.append(xor_checksum(frame))
    return bytes(frame)


def extract_pid_data(response, pid):
    """Haal de databytes uit een Mode 01 antwoord, of None als het niet klopt."""
    if not response or len(response) < 5:
        return None
    payload = response[4:-1]
    if len(payload) < 3:
        return None
    if payload[0] != 0x41 or payload[1] != pid:   # positief Mode 01 antwoord
        return None
    return payload[2:]


def _u16(d):
    return (d[0] << 8) | d[1]


# naam: (pid, minimum aantal databytes, omrekening)
PIDS = {
    "rpm":      (0x0C, 2, lambda d: _u16(d) / 4.0),
    "throttle": (0x11, 1, lambda d: d[0] * 100.0 / 255.0),
    "load":     (0x04, 1, lambda d: d[0] * 100.0 / 255.0),
    "speed":    (0x0D, 1, lambda d: d[0]),
    "maf":      (0x10, 2, lambda d: _u16(d) / 100.0),
    "timing":   (0x0E, 1, lambda d: d[0] / 2.0 - 64.0),
    "coolant":  (0x05, 1, lambda d: d[0] - 40),
    "intake":   (0x0F, 1, lambda d: d[0] - 40),
    "stft":     (0x06, 1, lambda d: (d[0] - 128) * 100.0 / 128.0),
    "ltft":     (0x07, 1, lambda d: (d[0] - 128) * 100.0 / 128.0),
    "voltage":  (0x42, 2, lambda d: _u16(d) / 1000.0),
    "fuel":     (0x2F, 1, lambda d: d[0] * 100.0 / 255.0),   # TODO verifiëren: niet elke DME beantwoordt dit
    "ambient":  (0x46, 1, lambda d: d[0] - 40),                  # buitentemp als de K-Bus niets geeft
}

PRIORITY = {
    "fast":   ["rpm", "throttle"],
    "medium": ["load", "speed", "maf", "timing"],
    "slow":   ["coolant", "intake", "stft", "ltft", "voltage", "fuel", "ambient"],
}
UNSUPPORTED_AFTER = 3     # zoveel keer achter elkaar geen antwoord (terwijl de DME wel praat) = niet ondersteund
RETRY_UNSUPPORTED = 60    # zo'n PID daarna maar elke 60e ronde nog eens proberen
EVERY = {"fast": 1, "medium": 3, "slow": 10}          # ronde-interval per groep
MAX_AGE = {"fast": 1.5, "medium": 3.0, "slow": 15.0}  # seconden tot stale
GROUP_OF = {name: grp for grp, names in PRIORITY.items() for name in names}


def due_names(cycle):
    """Welke waarden zijn in deze ronde aan de beurt (snel altijd)."""
    names = []
    for grp, every in EVERY.items():
        if cycle % every == 0:
            names.extend(PRIORITY[grp])
    return names


class MEV9Reader(QThread):
    """Geeft live data terug via data_received(dict) en status via status_changed(str).

    Status: CONNECTING (poort open, nog geen antwoord), ONLINE, OFFLINE.
    """

    data_received = pyqtSignal(dict)
    error_received = pyqtSignal(str)
    status_changed = pyqtSignal(str)
    unsupported_changed = pyqtSignal(object)   # set van namen die de DME niet kent (bv. {"voltage", "fuel"})

    UPDATE_INTERVAL = 0.20
    OFFLINE_INTERVAL = 1.0     # rustiger pollen zolang de DME niet antwoordt
    RECONNECT_INTERVAL = 2.0
    OFFLINE_AFTER = 3          # rondes zonder enig antwoord

    def __init__(self, port="/dev/bmw-obd", parent=None):
        super().__init__(parent)
        self.port = port
        self.running = True
        self.ser = None
        self.status = None
        self.values = {}
        self.stamps = {}
        self._dead_cycles = 0
        self._last_error = None
        self.fail_counts = {}      # naam -> opeenvolgende mislukte reads
        self.supported = None      # set PIDs die de DME zegt te kennen (None = nog niet opgevraagd)
        self.cycle_no = 0

    # ---- laag niveau ----
    @staticmethod
    def xor_checksum(data):
        return xor_checksum(data)

    def kwp_request(self, payload, timeout=0.35):
        """Stuur een KWP-frame en lees het antwoord; None bij geen/ongeldig antwoord."""
        frame = build_frame(payload)
        self.ser.reset_input_buffer()

        # BMW K-line byte timing
        for byte in frame:
            self.ser.write(bytes([byte]))
            time.sleep(0.005)
        self.ser.flush()

        # TODO verifiëren: USB/K-line adapter echoot onze bytes
        self.ser.read(len(frame))

        old_timeout = self.ser.timeout
        self.ser.timeout = timeout
        try:
            header = self.ser.read(4)
            if len(header) != 4 or header[0] != 0xB8:
                return None
            rest = self.ser.read(header[3] + 1)   # payload + checksum
            if len(rest) != header[3] + 1:
                return None
        finally:
            self.ser.timeout = old_timeout

        response = header + rest
        if xor_checksum(response[:-1]) != response[-1]:
            return None
        return response

    def read_pid(self, pid):
        return extract_pid_data(self.kwp_request(bytes([0x01, pid])), pid)

    # ---- status / poort ----
    def _set_status(self, status):
        if status != self.status:
            self.status = status
            self.status_changed.emit(status)

    def _report(self, message):
        if message != self._last_error:    # niet elke seconde dezelfde fout melden
            self._last_error = message
            self.error_received.emit(message)

    def _sleep(self, seconds):
        end = time.monotonic() + seconds
        while self.running and time.monotonic() < end:
            time.sleep(0.05)

    def _close_port(self):
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None

    def _open_port(self):
        try:
            self.ser = serial.Serial(
                port=self.port,
                baudrate=9600,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_EVEN,
                stopbits=serial.STOPBITS_ONE,
                timeout=0.35,
                write_timeout=1.0,
            )
        except Exception as error:
            self._set_status("OFFLINE")
            self._report(f"Kan {self.port} niet openen: {error}")
            return False
        self.ser.dtr = False   # K-line mode
        self.ser.rts = False
        time.sleep(0.5)
        self.ser.reset_input_buffer()
        self.ser.reset_output_buffer()
        self._last_error = None
        self._dead_cycles = 0
        self.supported = None      # na elke (her)verbinding opnieuw opvragen
        self._set_status("CONNECTING")
        return True

    # ---- ronde ----
    def discover_supported(self):
        """Vraag de DME welke Mode 01 PIDs hij kent (bitmaps in PID 00, 20, 40, 60). Lege set = geen antwoord."""
        found = set()
        for base in (0x00, 0x20, 0x40, 0x60):
            data = self.read_pid(base)
            if data is None or len(data) < 4:
                break
            bits = int.from_bytes(data[:4], "big")
            got = {base + i + 1 for i in range(32) if bits & (1 << (31 - i))}
            found |= got
            if base + 0x20 not in got:
                break
        return found

    def unsupported_names(self):
        if not self.supported:
            return set()
        return {n for n, (pid, *_rest) in PIDS.items() if pid not in self.supported}

    def _skip(self, name, cycle):
        """PID die de DME niet kent (bitmap) of niet beantwoordt: niet elke ronde 0,35 s verspillen."""
        if self.supported and PIDS[name][0] not in self.supported:
            return True
        return self.fail_counts.get(name, 0) >= UNSUPPORTED_AFTER and cycle % RETRY_UNSUPPORTED != 0

    def poll_cycle(self, cycle):
        """Lees de waarden die nu aan de beurt zijn. Geeft het aantal gelukte reads.

        Een PID die niet antwoordt mag de rest van de ronde niet blokkeren: alleen als er in
        deze ronde nog NIETS antwoordde (en twee reads achter elkaar faalden) praat de DME
        blijkbaar niet en stoppen we de ronde.
        """
        names = ["rpm"] if self.status == "OFFLINE" else due_names(cycle)
        ok_count = 0
        consecutive_fail = 0
        for name in names:
            if not self.running:
                break
            if self._skip(name, cycle):
                continue
            pid, min_len, convert = PIDS[name]
            data = self.read_pid(pid)
            if data is None or len(data) < min_len:
                consecutive_fail += 1
                self.fail_counts[name] = self.fail_counts.get(name, 0) + 1
                if self.fail_counts[name] == UNSUPPORTED_AFTER and ok_count > 0:
                    self.error_received.emit(f"OBD: {name} (PID {pid:02X}) wordt niet beantwoord door de DME")
                if consecutive_fail >= 2 and ok_count == 0:   # DME antwoordt helemaal niet
                    break
                continue
            consecutive_fail = 0
            self.fail_counts[name] = 0
            ok_count += 1
            self.values[name] = convert(data)
            self.stamps[name] = time.monotonic()
        return ok_count

    def snapshot(self, now=None):
        """Huidige waarden; verouderde waarden zijn None."""
        now = time.monotonic() if now is None else now
        out = {}
        for name in PIDS:
            stamp = self.stamps.get(name)
            fresh = stamp is not None and now - stamp <= MAX_AGE[GROUP_OF[name]]
            out[name] = self.values.get(name) if fresh else None
        return out

    # ---- thread ----
    def run(self):
        if serial is None:
            self._set_status("OFFLINE")
            self.error_received.emit("pyserial is niet geïnstalleerd")
            return

        cycle = 0
        while self.running:
            if self.ser is None:
                if not self._open_port():
                    self._sleep(self.RECONNECT_INTERVAL)
                    continue
            try:
                if not self.supported:
                    found = self.discover_supported()
                    if found:
                        self.supported = found
                        self.unsupported_changed.emit(self.unsupported_names())
                        missing = ", ".join(sorted(self.unsupported_names())) or "geen"
                        self.error_received.emit(f"OBD: DME kent niet: {missing}")
                ok = self.poll_cycle(cycle)
            except Exception as error:   # o.a. USB-kabel eruit
                self._close_port()
                self._set_status("OFFLINE")
                self._report(f"OBD-verbinding weg: {error}")
                self.data_received.emit(self.snapshot())
                self._sleep(self.RECONNECT_INTERVAL)
                continue

            if ok:
                self._dead_cycles = 0
                self._last_error = None
                self._set_status("ONLINE")
            else:
                self._dead_cycles += 1
                if self._dead_cycles >= self.OFFLINE_AFTER:
                    self._set_status("OFFLINE")
                    self._report("DME antwoordt niet")

            self.data_received.emit(self.snapshot())
            cycle += 1
            self._sleep(self.OFFLINE_INTERVAL if self.status == "OFFLINE" else self.UPDATE_INTERVAL)

        self._close_port()

    def stop(self):
        self.running = False
        self.wait(3000)
