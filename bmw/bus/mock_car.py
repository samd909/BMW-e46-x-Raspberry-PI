"""Demo: speelt echte K-Bus-frames af (deuren, buitentemperatuur, MFL-volume) in kbus.frame_queue.

Zo loopt de demo door precies dezelfde decodeer-code als de echte bus.
"""
from PyQt6.QtCore import QObject, QTimer

from bmw.bus.kbus import frame_bytes

# (seconde in de cyclus, deurbyte, klepbyte)
SCRIPT = [(0, 0x00, 0x00), (4, 0x01, 0x00), (8, 0x00, 0x00), (11, 0x00, 0x40),
          (15, 0x00, 0x00), (18, 0x02, 0x00), (19, 0x06, 0x00), (24, 0x00, 0x00), (27, 0x00, 0x20)]
CYCLE_S = 31


class MockCar(QObject):
    def __init__(self, kbus, parent=None):
        super().__init__(parent)
        self.kbus = kbus
        self.t = 0
        self._last = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def start(self):
        self._timer.start(1000)
        self._tick()

    def stop(self):
        self._timer.stop()

    def _put(self, hex_payload):
        try:
            self.kbus.frame_queue.put_nowait(frame_bytes(hex_payload))
        except Exception:
            pass

    def _tick(self):
        t = self.t % CYCLE_S
        cur = [s for s in SCRIPT if s[0] <= t][-1]
        if cur != self._last:
            self._last = cur
            self._put(f"00 05 BF 7A {cur[1]:02X} {cur[2]:02X}")
        if self.t % 5 == 0:
            self._put("80 05 BF 19 08 58")                     # buiten 8 °C
        if self.t % 13 in (7, 8):
            self._put("50 04 68 32 11")                         # VOL+ (MFL)
        if self.t % 13 in (11, 12):
            self._put("50 04 68 32 10")                         # VOL-
        self.t += 1
