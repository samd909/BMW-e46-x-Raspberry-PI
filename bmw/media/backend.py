"""Gedeelde datamodellen en basisklasse voor de Bluetooth-backends (BlueZ en demo)."""
from dataclasses import dataclass, field
from typing import Optional

from PyQt6.QtCore import QObject, pyqtSignal


@dataclass
class BtDevice:
    path: str
    name: str
    address: str
    paired: bool = False
    connected: bool = False
    trusted: bool = False
    icon: str = ""          # BlueZ icon-hint, bv. "phone"
    busy: bool = False      # verbinden/koppelen bezig


@dataclass
class BtPlayer:
    status: str = "stopped"     # playing / paused / stopped
    title: str = ""
    artist: str = ""
    album: str = ""
    duration_ms: int = 0
    position_ms: int = 0
    stamp: float = 0.0          # time.monotonic() waarop position_ms gold
    source: str = ""            # naam van de app (bv. Spotify), als de telefoon die geeft
    device_name: str = ""


@dataclass
class BtSnapshot:
    available: bool = False
    error: str = "Bluetooth start..."
    powered: bool = False
    scanning: bool = False
    pairing: bool = False
    adapter_name: str = ""
    devices: list = field(default_factory=list)
    player: Optional[BtPlayer] = None
    volume: Optional[int] = None    # 0..100, None = onbekend


class BluetoothBackend(QObject):
    """Interface die de MEDIA-pagina gebruikt. `snapshot` wordt nooit in-place aangepast."""
    changed = pyqtSignal()          # snapshot is vervangen
    notice = pyqtSignal(str)        # korte melding voor de gebruiker / het log

    def __init__(self, parent=None):
        super().__init__(parent)
        self.snapshot = BtSnapshot()

    # levenscyclus
    def start(self): ...
    def shutdown(self): ...

    # apparaten
    def connect_device(self, path): ...
    def disconnect_device(self, path): ...
    def forget_device(self, path): ...
    def pair_device(self, path): ...
    def set_scanning(self, on): ...
    def set_pairing_mode(self, on): ...

    # muziek
    def play_pause(self): ...
    def next(self): ...
    def previous(self): ...
    def set_volume(self, percent): ...
