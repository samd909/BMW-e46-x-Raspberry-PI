"""GPS: gpsd-client met reconnect, en een MockGps die een rondrit afspeelt voor --demo."""
import json
import math
import socket
import threading
import time

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from bmw.nav.models import Position

MS_TO_KMH = 3.6


class GpsBackend(QObject):
    position = pyqtSignal(object)    # Position
    fix_changed = pyqtSignal(bool)

    def start(self): ...
    def stop(self): ...


def parse_tpv(line):
    """Eén gpsd JSON-regel -> Position, of None als het geen bruikbare TPV is.

    mode: 1 = geen fix, 2 = 2D, 3 = 3D. Zonder fix geven we een Position met fix=False terug.
    """
    try:
        d = json.loads(line)
    except ValueError:
        return None
    if d.get("class") != "TPV":
        return None
    if d.get("mode", 0) < 2 or "lat" not in d or "lon" not in d:
        return Position(0.0, 0.0, fix=False)
    return Position(float(d["lat"]), float(d["lon"]), float(d.get("speed", 0.0)) * MS_TO_KMH,
                    float(d.get("track", 0.0)), True)


class GpsService(GpsBackend):
    def __init__(self, host="127.0.0.1", port=2947, parent=None):
        super().__init__(parent)
        self.host, self.port = host, port
        self._stop = threading.Event()
        self._fix = False

    def start(self):
        threading.Thread(target=self._run, name="gpsd", daemon=True).start()

    def stop(self):
        self._stop.set()

    def _set_fix(self, fix):
        if fix != self._fix:
            self._fix = fix
            self.fix_changed.emit(fix)

    def _run(self):
        while not self._stop.is_set():
            try:
                with socket.create_connection((self.host, self.port), timeout=5) as s:
                    s.sendall(b'?WATCH={"enable":true,"json":true};\n')
                    s.settimeout(5)
                    buf = b""
                    while not self._stop.is_set():
                        try:
                            chunk = s.recv(4096)
                        except socket.timeout:
                            self._set_fix(False)      # gpsd stuurt niets meer: fix kwijt
                            continue
                        if not chunk:
                            break
                        buf += chunk
                        *lines, buf = buf.split(b"\n")
                        for line in lines:
                            pos = parse_tpv(line.decode("utf-8", "replace"))
                            if pos is not None:
                                self._set_fix(pos.fix)
                                if pos.fix:
                                    self.position.emit(pos)
            except OSError:
                pass
            self._set_fix(False)
            self._stop.wait(3)      # opnieuw proberen (gpsd nog niet gestart / USB eruit)


# ---------- demo ----------
# Rondje door Eindhoven-centrum (lat, lon); alleen om in --demo iets te laten rijden.
DEMO_LOOP = [(51.4416, 5.4697), (51.4440, 5.4750), (51.4461, 5.4830), (51.4440, 5.4905),
             (51.4395, 5.4930), (51.4350, 5.4880), (51.4330, 5.4790), (51.4350, 5.4710),
             (51.4390, 5.4670)]


def _dist_m(a, b):
    dlat = math.radians(b[0] - a[0])
    dlon = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return 6371000 * math.hypot(dlat, dlon)


def _bearing(a, b):
    dlon = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    dlat = math.radians(b[0] - a[0])
    return (math.degrees(math.atan2(dlon, dlat)) + 360) % 360


def walk(points, speed_mps, t):
    """Positie en koers na t seconden lopen langs een gesloten lijn."""
    loop = list(points) + [points[0]]
    segs = [_dist_m(loop[i], loop[i + 1]) for i in range(len(loop) - 1)]
    d = (speed_mps * t) % sum(segs)
    for i, length in enumerate(segs):
        if d <= length:
            f = d / length if length else 0
            a, b = loop[i], loop[i + 1]
            return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f), _bearing(a, b)
        d -= length
    return loop[0], 0.0


class MockGps(GpsBackend):
    def __init__(self, speed_kmh=45.0, parent=None):
        super().__init__(parent)
        self.speed_kmh = speed_kmh
        self._t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def start(self):
        self.fix_changed.emit(True)
        self._timer.start(1000)
        self._tick()

    def stop(self):
        self._timer.stop()

    def _tick(self):
        (lat, lon), heading = walk(DEMO_LOOP, self.speed_kmh / MS_TO_KMH, time.monotonic() - self._t0)
        self.position.emit(Position(lat, lon, self.speed_kmh, heading, True))
