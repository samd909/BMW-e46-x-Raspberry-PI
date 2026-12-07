"""Albumhoes ophalen. BlueZ geeft geen hoes mee, dus zoeken we hem (optioneel) op iTunes.

Alleen artiest + titel gaan naar het internet, en alleen als `cover_art_online` aan staat.
Resultaten worden gecachet in ~/.cache/bmw-e46/covers; zonder internet blijft de hoes leeg.
"""
import hashlib
import json
import threading
import urllib.parse
import urllib.request
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal

CACHE = Path.home() / ".cache" / "bmw-e46" / "covers"


class CoverFetcher(QObject):
    ready = pyqtSignal(str, bytes)   # sleutel, afbeeldingsdata (leeg = niets gevonden)

    def __init__(self, enabled=True, parent=None):
        super().__init__(parent)
        self.enabled = enabled
        self._pending = set()
        self.allow_online = lambda: True    # extra regel van buitenaf (bv. nooit via telefoondata)

    @staticmethod
    def key(artist, album, title):
        return hashlib.sha1(f"{artist}|{album or title}".lower().encode()).hexdigest()

    def request(self, artist, album, title):
        key = self.key(artist, album, title)
        f = CACHE / f"{key}.jpg"
        if f.is_file():
            self.ready.emit(key, f.read_bytes())
            return key
        if self.enabled and self.allow_online() and key not in self._pending and (artist or title):
            self._pending.add(key)
            threading.Thread(target=self._fetch, args=(key, artist, album, title), daemon=True).start()
        return key

    def _fetch(self, key, artist, album, title):
        data = b""
        try:
            term = urllib.parse.quote(f"{artist} {album or title}".strip())
            url = f"https://itunes.apple.com/search?term={term}&entity=song&limit=1"
            with urllib.request.urlopen(url, timeout=5) as r:
                results = json.load(r).get("results", [])
            if results:
                art = results[0]["artworkUrl100"].replace("100x100", "400x400")
                with urllib.request.urlopen(art, timeout=5) as r:
                    data = r.read()
                CACHE.mkdir(parents=True, exist_ok=True)
                (CACHE / f"{key}.jpg").write_bytes(data)
        except Exception:
            pass   # geen internet / niets gevonden: stil terugvallen op het standaard-icoon
        finally:
            self._pending.discard(key)
            self.ready.emit(key, data)
