"""Demo-backend: nep-telefoons en een nep-nummer, zodat de MEDIA-pagina zonder Bluetooth te zien is."""
import time
from dataclasses import replace

from PyQt6.QtCore import QTimer

from bmw.media.backend import BluetoothBackend, BtDevice, BtPlayer, BtSnapshot

TRACKS = [
    ("Sultans of Swing", "Dire Straits", "Dire Straits", 348000),
    ("Moonlight Shadow", "Mike Oldfield", "Crises", 217000),
    ("Africa", "Toto", "Toto IV", 295000),
]


class MockBluetooth(BluetoothBackend):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._devs = [
            BtDevice("/mock/a", "Sam's iPhone", "AA:AA:AA:AA:AA:01", True, True, True, "phone"),
            BtDevice("/mock/b", "Pixel 8", "AA:AA:AA:AA:AA:02", True, False, True, "phone"),
            BtDevice("/mock/c", "Oude Samsung", "AA:AA:AA:AA:AA:03", True, False, True, "phone"),
        ]
        self._nearby = [BtDevice("/mock/n", "Galaxy S24", "AA:AA:AA:AA:AA:09", False, False, False, "phone")]
        self._track = 0
        self._pos = 42000
        self._stamp = time.monotonic()
        self._status = "playing"
        self._vol = 60
        self._scan = False
        self._pair = False
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._advance)

    def start(self):
        self._tick.start(500)
        self._push()

    def shutdown(self):
        self._tick.stop()

    def _now(self):
        pos = self._pos
        if self._status == "playing":
            pos += int((time.monotonic() - self._stamp) * 1000)
        return pos

    def _advance(self):
        if self._now() >= TRACKS[self._track][3]:
            self.next()

    def _push(self):
        devs = [replace(d) for d in self._devs]
        if self._scan:
            devs += [replace(d) for d in self._nearby]
        connected = next((d for d in devs if d.connected), None)
        player = None
        if connected:
            title, artist, album, dur = TRACKS[self._track]
            player = BtPlayer(self._status, title, artist, album, dur, self._now(),
                              time.monotonic(), "Spotify", connected.name)
        self.snapshot = BtSnapshot(True, "", True, self._scan, self._pair, "BMW E46",
                                   devs, player, self._vol)
        self.changed.emit()

    def _freeze(self):
        self._pos = self._now()
        self._stamp = time.monotonic()

    def connect_device(self, path):
        for d in self._devs:
            d.connected = d.path == path
        self._push()

    def disconnect_device(self, path):
        for d in self._devs:
            if d.path == path:
                d.connected = False
        self._push()

    def forget_device(self, path):
        self._devs = [d for d in self._devs if d.path != path]
        self._push()

    def pair_device(self, path):
        for d in self._nearby:
            if d.path == path:
                self._devs.append(replace(d, paired=True, trusted=True))
                self._nearby.remove(d)
                break
        self.connect_device(path)

    def set_scanning(self, on):
        self._scan = on
        self._push()

    def set_pairing_mode(self, on):
        self._pair = on
        self._push()

    def play_pause(self):
        self._freeze()
        self._status = "paused" if self._status == "playing" else "playing"
        self._push()

    def next(self):
        self._track = (self._track + 1) % len(TRACKS)
        self._pos, self._stamp = 0, time.monotonic()
        self._push()

    def previous(self):
        self._track = (self._track - 1) % len(TRACKS)
        self._pos, self._stamp = 0, time.monotonic()
        self._push()

    def set_volume(self, percent):
        self._vol = max(0, min(100, int(percent)))
        self._push()
