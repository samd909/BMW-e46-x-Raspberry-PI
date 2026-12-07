"""Nepdata voor demo-modus: dezelfde signalen als MEV9Reader, zonder hardware."""
import math
import time

from PyQt6.QtCore import QObject, QTimer, pyqtSignal


class MockReader(QObject):
    data_received = pyqtSignal(dict)
    error_received = pyqtSignal(str)
    status_changed = pyqtSignal(str)
    unsupported_changed = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def start(self):
        self.status_changed.emit("DEMO")
        self._timer.start(200)

    def stop(self):
        self._timer.stop()

    def _tick(self):
        t = time.monotonic() - self._t0
        wave = (math.sin(t / 2.0) + 1) / 2  # 0..1
        self.data_received.emit({
            "rpm": 900 + wave * 5000,
            "throttle": wave * 80,
            "coolant": 88 + math.sin(t / 20) * 2,
            "intake": 32 + wave * 6,
            "maf": 3 + wave * 70,
            "timing": 8 + wave * 22,
            "load": 15 + wave * 70,
            "speed": wave * 120,
            "voltage": 13.9 + math.sin(t) * 0.1,
            "stft": math.sin(t / 3) * 4,
            "ltft": 1.5,
            "fuel": 62 - (t / 60) % 40,
        })
