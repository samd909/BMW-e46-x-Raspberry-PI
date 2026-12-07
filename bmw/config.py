"""Configuratie: standaardwaarden < config.toml < command-line opties."""
import argparse
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config.toml"


@dataclass
class Config:
    kbus_port: str = "/dev/bmw-ibus"
    obd_port: str = "/dev/bmw-obd"
    baud: int = 9600
    width: int = 1024
    height: int = 600
    live_tx: bool = False   # K-Bus TX staat standaard UIT
    demo: bool = False      # nepdata, geen hardware nodig
    bt_name: str = "BMW E46"          # naam waaronder de telefoon de Pi ziet
    bt_auto_connect: bool = True      # laatst gebruikte telefoon na opstarten proberen te verbinden
    cover_art_online: bool = True     # albumhoes zoeken op internet (stuurt artiest+titel naar iTunes)


def load_config(argv=None) -> Config:
    ap = argparse.ArgumentParser(description="BMW E46 dashboard")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG), help="pad naar config.toml")
    ap.add_argument("--port", help="K-Bus seriële poort")
    ap.add_argument("--obd-port", help="OBD2/MEV9 seriële poort")
    ap.add_argument("--baud", type=int)
    ap.add_argument("--demo", action="store_true", help="nepdata, geen hardware nodig")
    args = ap.parse_args(argv)

    cfg = Config()
    path = Path(args.config)
    if path.is_file():
        with path.open("rb") as f:
            raw = tomllib.load(f)
        serial = raw.get("serial", {})
        display = raw.get("display", {})
        safety = raw.get("safety", {})
        cfg.kbus_port = serial.get("kbus_port", cfg.kbus_port)
        cfg.obd_port = serial.get("obd_port", cfg.obd_port)
        cfg.baud = serial.get("baud", cfg.baud)
        cfg.width = display.get("width", cfg.width)
        cfg.height = display.get("height", cfg.height)
        cfg.live_tx = safety.get("live_tx", cfg.live_tx)
        cfg.demo = raw.get("app", {}).get("demo", cfg.demo)
        media = raw.get("media", {})
        cfg.bt_name = media.get("bluetooth_name", cfg.bt_name)
        cfg.bt_auto_connect = media.get("auto_connect", cfg.bt_auto_connect)
        cfg.cover_art_online = media.get("cover_art_online", cfg.cover_art_online)

    if args.port:
        cfg.kbus_port = args.port
    if args.obd_port:
        cfg.obd_port = args.obd_port
    if args.baud:
        cfg.baud = args.baud
    if args.demo:
        cfg.demo = True
    return cfg
