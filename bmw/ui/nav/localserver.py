"""Klein lokaal HTTP-servertje (alleen 127.0.0.1) voor de kaartpagina en het PMTiles-bestand.

Chromium laat file:// geen Range-requests doen; PMTiles heeft die nodig. Het is geen tile-server:
alleen statische bestanden met Range-ondersteuning. Het bestand onder /data/ wordt per request
opgezocht, zodat het omzetten van de `current`-symlink (kaart-update) meteen werkt.
"""
import re
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
         ".pbf": "application/x-protobuf", ".json": "application/json", ".pmtiles": "application/octet-stream"}


def safe_join(root, rel):
    """root/rel, maar None als het pad uit root zou ontsnappen (../ of symlink-trucs)."""
    root = Path(root).resolve()
    target = (root / rel.lstrip("/")).resolve()
    return target if target == root or root in target.parents else None


def parse_range(header, size):
    """'bytes=a-b' -> (start, end) inclusief, of None als het geen geldige enkele range is."""
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", header or "")
    if not m or (not m.group(1) and not m.group(2)):
        return None
    if m.group(1):
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else size - 1
    else:                                    # suffix: laatste N bytes
        start, end = max(0, size - int(m.group(2))), size - 1
    end = min(end, size - 1)
    return (start, end) if 0 <= start <= end else None


class _Handler(BaseHTTPRequestHandler):
    server_version = "bmw-local"

    def log_message(self, *a):
        pass

    def _resolve(self):
        path = unquote(urlparse(self.path).path)
        if path.startswith("/app/"):
            return safe_join(self.server.web_root, path[5:])
        if path.startswith("/data/"):
            root = self.server.data_root()
            return safe_join(root, path[6:]) if root else None
        return None

    def do_HEAD(self):
        self._serve(head=True)

    def do_GET(self):
        self._serve(head=False)

    def _serve(self, head):
        f = self._resolve()
        if f is None or not f.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        size = f.stat().st_size
        rng = parse_range(self.headers.get("Range"), size)
        if self.headers.get("Range") and rng is None:
            self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return
        start, end = rng if rng else (0, size - 1)
        self.send_response(HTTPStatus.PARTIAL_CONTENT if rng else HTTPStatus.OK)
        self.send_header("Content-Type", TYPES.get(f.suffix, "application/octet-stream"))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1 if size else 0))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Cache-Control", "no-store" if f.suffix in (".html", ".js") else "max-age=3600")
        self.end_headers()
        if head or not size:
            return
        try:
            with f.open("rb") as fh:
                fh.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = fh.read(min(256 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass


class LocalServer:
    def __init__(self, web_root, data_root_fn):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.web_root = Path(web_root)
        self.httpd.data_root = data_root_fn
        self.port = self.httpd.server_address[1]
        self._t = threading.Thread(target=self.httpd.serve_forever, name="mapserver", daemon=True)

    def start(self):
        self._t.start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    @property
    def base(self):
        return f"http://127.0.0.1:{self.port}"
