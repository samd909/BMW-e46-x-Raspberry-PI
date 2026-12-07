"""Autotoestand uit K-Bus-frames: deuren/kleppen en buitentemperatuur, plus MFL-volumeknoppen.

Alle bitposities en commando's hieronder komen uit publieke I-Bus documentatie en zijn
NOG NIET in de auto bevestigd (TODO verifiëren). Ze staan bewust op één plek, zodat je ze met
sniff-mode (frames in SETTINGS → LOG) kunt controleren en hier kunt aanpassen.
"""
from dataclasses import dataclass, replace
from typing import Optional

from bmw.bus.kbus_messages import CMD_VOLUME, MFL, RAD, VOLUME, Frame

GM, IKE, GLO = 0x00, 0x80, 0xBF

# GM -> GLO, commando 0x7A: deur-/klepstatus. TODO verifiëren (bits en volgorde).
CMD_DOORS = 0x7A
DOOR_BITS = {"fl": 0x01, "fr": 0x02, "rl": 0x04, "rr": 0x08}     # byte 1: deuren open
FLAP_BITS = {"hood": 0x20, "trunk": 0x40}                         # byte 2: kleppen open

# IKE -> GLO, commando 0x19: buitentemperatuur en koelwater (signed byte, °C). TODO verifiëren.
CMD_TEMP = 0x19

PARTS = ("fl", "fr", "rl", "rr", "hood", "trunk")


@dataclass(frozen=True)
class CarState:
    fl: bool = False
    fr: bool = False
    rl: bool = False
    rr: bool = False
    hood: bool = False
    trunk: bool = False
    outside_c: Optional[float] = None

    @property
    def anything_open(self):
        return any(getattr(self, p) for p in PARTS)

    def open_names(self):
        names = {"fl": "bestuurder", "fr": "bijrijder", "rl": "links achter", "rr": "rechts achter",
                 "hood": "motorkap", "trunk": "kofferbak"}
        return [names[p] for p in PARTS if getattr(self, p)]


def _signed(b):
    return b - 256 if b > 127 else b


def apply_frame(state, frame):
    """Nieuwe CarState na dit frame (ongewijzigd object als het frame niets relevants bevat)."""
    d = frame.data
    if frame.src == GM and frame.cmd == CMD_DOORS and len(d) >= 3:
        doors = {k: bool(d[1] & bit) for k, bit in DOOR_BITS.items()}
        flaps = {k: bool(d[2] & bit) for k, bit in FLAP_BITS.items()}
        return replace(state, **doors, **flaps)
    if frame.src == IKE and frame.cmd == CMD_TEMP and len(d) >= 2:
        return replace(state, outside_c=float(_signed(d[1])))
    return state


def volume_step(frame):
    """+1 / -1 als dit een MFL-volumeknop is (MFL -> radio, 0x32), anders 0."""
    if frame.src == MFL and frame.dst == RAD and frame.cmd == CMD_VOLUME and len(frame.data) >= 2:
        return {"VOL+": 1, "VOL-": -1}.get(VOLUME.get(frame.data[1]), 0)
    return 0


def describe_state(frame):
    """Uitleg voor het log, zodat je de decodering kunt vergelijken met wat de auto doet."""
    s = apply_frame(CarState(), frame)
    if frame.src == GM and frame.cmd == CMD_DOORS and len(frame.data) >= 3:
        return "open: " + (", ".join(s.open_names()) or "niets")
    if frame.src == IKE and frame.cmd == CMD_TEMP and s.outside_c is not None:
        return f"buiten {s.outside_c:.0f}°C"
    return ""
