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
    mfl_volume: bool = True           # stuurknoppen VOL+/VOL- regelen het volume van de Pi
    mfl_volume_step: int = 5
    # [nav]
    data_dir: str = "/home/pi/bmw-data"
    gpsd_host: str = "127.0.0.1"
    gpsd_port: int = 2947
    valhalla_url: str = "http://127.0.0.1:8002"
    online_geocoder: bool = True
    # [net]
    bt_tether: bool = True            # internet via Bluetooth (PAN/NAP) van de telefoon proberen
    phone_hotspot_ssid: str = ""
    home_wifi_ssid: str = ""
    # [mapdata]
    manifest_url: str = "https://github.com/samd909/e46-mapdata/releases/latest/download/manifest.json"
    keep_versions: int = 2
    # [phone_data]
    phone_data_mode: str = "small"    # off | small
    monthly_cap_mb: int = 20


def load_config(argv=None) -> Config:
    ap = argparse.ArgumentParser(description="BMW E46 dashboard")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG), help="pad naar config.toml")
    ap.add_argument("--port", help="K-Bus seriële poort")
    ap.add_argument("--obd-port", help="OBD2/MEV9 seriële poort")
    ap.add_argument("--baud", type=int)
    ap.add_argument("--data-dir", help="map met mapdata/ (kaart, routetiles)")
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
        nav, net = raw.get("nav", {}), raw.get("net", {})
        cfg.data_dir = nav.get("data_dir", cfg.data_dir)
        cfg.gpsd_host = nav.get("gpsd_host", cfg.gpsd_host)
        cfg.gpsd_port = nav.get("gpsd_port", cfg.gpsd_port)
        cfg.valhalla_url = nav.get("valhalla_url", cfg.valhalla_url)
        cfg.online_geocoder = nav.get("online_geocoder", cfg.online_geocoder)
        cfg.bt_tether = net.get("bt_tether", cfg.bt_tether)
        cfg.phone_hotspot_ssid = net.get("phone_hotspot_ssid", cfg.phone_hotspot_ssid)
        cfg.home_wifi_ssid = net.get("home_wifi_ssid", cfg.home_wifi_ssid)
        mapdata, phone = raw.get("mapdata", {}), raw.get("phone_data", {})
        cfg.manifest_url = mapdata.get("manifest_url", cfg.manifest_url)
        cfg.keep_versions = mapdata.get("keep_versions", cfg.keep_versions)
        cfg.phone_data_mode = phone.get("mode", cfg.phone_data_mode)
        cfg.monthly_cap_mb = phone.get("monthly_cap_mb", cfg.monthly_cap_mb)
        media = raw.get("media", {})
        cfg.bt_name = media.get("bluetooth_name", cfg.bt_name)
        cfg.bt_auto_connect = media.get("auto_connect", cfg.bt_auto_connect)
        cfg.cover_art_online = media.get("cover_art_online", cfg.cover_art_online)
        cfg.mfl_volume = media.get("mfl_volume", cfg.mfl_volume)
        cfg.mfl_volume_step = media.get("mfl_volume_step", cfg.mfl_volume_step)

    if args.port:
        cfg.kbus_port = args.port
    if args.obd_port:
        cfg.obd_port = args.obd_port
    if args.baud:
        cfg.baud = args.baud
    if args.data_dir:
        cfg.data_dir = args.data_dir
    if args.demo:
        cfg.demo = True
    return cfg
