"""Waar staat de kaartdata? <data_dir>/mapdata/current/ (symlink naar versions/<versie>/)."""
from pathlib import Path


def current_dir(data_dir):
    """De actieve kaartmap, of None als die er niet is."""
    d = Path(data_dir).expanduser() / "mapdata" / "current"
    return d.resolve() if d.is_dir() else None


def find_pmtiles(data_dir):
    """Pad van het PMTiles-bestand in de actieve map (nl.pmtiles heeft voorrang), of None."""
    d = current_dir(data_dir)
    if not d:
        return None
    files = sorted(d.glob("*.pmtiles"))
    return next((f for f in files if f.name == "nl.pmtiles"), files[0] if files else None)
