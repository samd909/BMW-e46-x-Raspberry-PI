"""Kaartweergave: MapLibre GL JS in een QWebEngineView, geladen via het lokale servertje."""
import json
from pathlib import Path

from PyQt6.QtCore import QUrl, pyqtSignal

try:
    from PyQt6.QtWebEngineCore import QWebEnginePage
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    HAVE_WEBENGINE = True
except ImportError:  # pragma: no cover
    HAVE_WEBENGINE = False
    QWebEngineView = object

from bmw.nav.mapdata import current_dir
from bmw.ui.nav.localserver import LocalServer

WEB_ROOT = Path(__file__).parent / "web"

if HAVE_WEBENGINE:
    class _Page(QWebEnginePage):
        message = pyqtSignal(str, str)      # sleutel, waarde (van console.log("BMW:sleutel:waarde"))

        def acceptNavigationRequest(self, url, nav_type, is_main_frame):
            # nooit de kaartpagina verlaten (geen webpagina's in het dashboard): alleen ons eigen servertje
            return url.host() == "127.0.0.1" and url.scheme() == "http"

        def createWindow(self, window_type):
            return None

        def javaScriptConsoleMessage(self, level, text, line, source):
            if text.startswith("BMW:"):
                key, _, val = text[4:].partition(":")
                self.message.emit(key, val)


class MapView(QWebEngineView):
    ready = pyqtSignal()
    follow_changed = pyqtSignal(bool)
    map_error = pyqtSignal(str)

    def __init__(self, data_dir, parent=None):
        super().__init__(parent)
        self.data_dir = data_dir
        self.server = LocalServer(WEB_ROOT, lambda: current_dir(self.data_dir))
        self.server.start()
        self._ready = False
        self._page = _Page(self)
        self.setPage(self._page)
        self._page.message.connect(self._on_message)

    def load_map(self, pmtiles_name, night=True):
        self._ready = False
        self.load(QUrl(f"{self.server.base}/app/index.html?tiles=/data/{pmtiles_name}&night={int(night)}"))

    def _on_message(self, key, val):
        if key == "ready":
            self._ready = True
            self.ready.emit()
        elif key == "follow":
            self.follow_changed.emit(val == "1")
        elif key == "error":
            self.map_error.emit(val)

    def _js(self, code):
        if self._ready:
            self._page.runJavaScript(code)

    def set_position(self, lat, lon, heading, speed_kmh):
        self._js(f"bmw.setPosition({lat:.6f},{lon:.6f},{heading:.1f},{speed_kmh:.1f})")

    def set_follow(self, on):
        self._js(f"bmw.setFollow({json.dumps(bool(on))})")

    def set_heading_up(self, on):
        self._js(f"bmw.setHeadingUp({json.dumps(bool(on))})")

    def zoom_by(self, d):
        self._js(f"bmw.zoomBy({d})")

    def set_night(self, on):
        self._js(f"bmw.setNight({json.dumps(bool(on))})")

    def shutdown(self):
        self.server.stop()
