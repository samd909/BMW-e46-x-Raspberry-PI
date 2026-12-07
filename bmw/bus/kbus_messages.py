"""K-/I-Bus berichten: frame-ontleding en decoders.

Frame: SRC LEN DST DATA... XOR  (LEN = aantal bytes na LEN, dus DST + DATA + XOR;
XOR over alle bytes inclusief checksum is 0).

Alle bytewaarden hieronder die met 'TODO verifiëren' staan zijn nog NIET in de auto
bevestigd. Gebruik sniff-mode (SETTINGS) om ze te controleren.
"""
from dataclasses import dataclass

# TODO verifiëren: namen/adressen uit publieke I-Bus documentatie
DEVICE_NAMES = {
    0x00: "GM",
    0x18: "CDC",
    0x3B: "GT",
    0x3F: "DIA",
    0x44: "EWS",
    0x50: "MFL",
    0x68: "RAD",
    0x80: "IKE",
    0xBF: "GLO",
    0xC0: "MID",
    0xC8: "TEL",
    0xD0: "LCM",
    0xE7: "OBC",
    0xF0: "BMBT",
    0xFF: "LOC",
}

MFL, RAD = 0x50, 0x68

# MFL -> radio, commando 0x32: volume. Komt overeen met de bestaande VOL+/VOL- payloads.
CMD_VOLUME = 0x32
VOLUME = {0x10: "VOL-", 0x11: "VOL+"}

# MFL -> radio, commando 0x3B: knop-events.
# TODO verifiëren: bovenste nibble = status (0x0_ druk, 0x1_ vasthouden, 0x2_ los),
# onderste nibble = knop. Alleen next/prev zijn aangenomen; de rest tonen we als ruwe byte.
CMD_BUTTON = 0x3B
BUTTON_STATE = {0x00: "druk", 0x10: "vast", 0x20: "los"}
BUTTONS = {0x01: "NEXT", 0x08: "PREV"}  # TODO verifiëren


def name_of(addr):
    return DEVICE_NAMES.get(addr, f"{addr:02X}")


def checksum(data):
    x = 0
    for v in data:
        x ^= v
    return x


@dataclass(frozen=True)
class Frame:
    src: int
    dst: int
    data: bytes      # commando + argumenten (zonder checksum)
    raw: bytes

    @property
    def cmd(self):
        return self.data[0] if self.data else None


def parse_frame(raw):
    """Maak een Frame van complete ruwe bytes. ValueError bij lengte/checksum-fout."""
    raw = bytes(raw)
    if len(raw) < 5:
        raise ValueError("frame te kort")
    if raw[1] != len(raw) - 2:
        raise ValueError("lengtebyte klopt niet")
    if checksum(raw) != 0:
        raise ValueError("checksum fout")
    return Frame(src=raw[0], dst=raw[2], data=raw[3:-1], raw=raw)


def describe(frame):
    """Korte mensleesbare uitleg van een frame (voor log en sniff-mode)."""
    f = frame
    if f.src == MFL and f.dst == RAD and f.cmd == CMD_VOLUME and len(f.data) >= 2:
        return VOLUME.get(f.data[1], f"VOLUME {f.data[1]:02X}")
    if f.src == MFL and f.dst == RAD and f.cmd == CMD_BUTTON and len(f.data) >= 2:
        b = f.data[1]
        state = BUTTON_STATE.get(b & 0xF0, f"{b & 0xF0:02X}")
        button = BUTTONS.get(b & 0x0F, f"knop {b & 0x0F:02X}?")
        return f"{button} ({state})"
    from bmw.bus.car_state import describe_state   # lokaal: car_state importeert dit bestand
    return describe_state(f)


def decode(raw):
    """Regel voor het log: 'RX 50→68 [MFL→RAD] 32 11  VOL+'. Ongeldig frame -> ruwe hex."""
    try:
        f = parse_frame(raw)
    except ValueError as e:
        return f"RX ONGELDIG ({e}) {bytes(raw).hex(' ').upper()}"
    text = describe(f)
    line = f"RX {f.src:02X}→{f.dst:02X} [{name_of(f.src)}→{name_of(f.dst)}] {f.data.hex(' ').upper()}"
    return f"{line}  {text}" if text else line
