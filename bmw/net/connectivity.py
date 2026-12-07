"""ConnectivityService: NetworkManager (D-Bus) -> NetState. Geen eigen pings, kost dus geen data."""
import asyncio
import threading

from PyQt6.QtCore import QObject, pyqtSignal

from bmw.net.state import NetState, classify

try:
    from dbus_next import BusType, Message, MessageType
    from dbus_next.aio import MessageBus
    HAVE_DBUS = True
except ImportError:  # pragma: no cover
    HAVE_DBUS = False

NM = "org.freedesktop.NetworkManager"
NM_PATH = "/org/freedesktop/NetworkManager"
PROPS = "org.freedesktop.DBus.Properties"
NM_CONNECTIVITY_FULL = 4
NM_DEVICE_TYPE_WIFI = 2
POLL_S = 15


class ConnectivityBackend(QObject):
    state_changed = pyqtSignal(object)      # NetState
    notice = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = NetState()
        self.available = False

    def start(self): ...
    def shutdown(self): ...

    def _set(self, state):
        if state != self.state:
            self.state = state
            self.state_changed.emit(state)


class ConnectivityService(ConnectivityBackend):
    def __init__(self, home_ssid="", phone_ssid="", parent=None):
        super().__init__(parent)
        self.home_ssid, self.phone_ssid = home_ssid, phone_ssid
        self._loop = None
        self._bus = None

    def start(self):
        if not HAVE_DBUS:
            self.notice.emit("NET: python-pakket 'dbus-next' ontbreekt")
            return
        threading.Thread(target=self._thread_main, name="netmgr", daemon=True).start()

    def shutdown(self):
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)

    def _thread_main(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.create_task(self._main())
        self._loop.run_forever()

    async def _main(self):
        try:
            self._bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
            await self._refresh()      # faalt als NetworkManager niet draait
            self.available = True
        except Exception as e:
            self.notice.emit(f"NET: NetworkManager niet beschikbaar ({e})")
            return
        while True:
            await asyncio.sleep(POLL_S)
            try:
                await self._refresh()
            except Exception as e:
                self.notice.emit(f"NET: status lezen mislukt ({e})")

    async def _props(self, path, iface):
        reply = await self._bus.call(Message(
            destination=NM, path=path, interface=PROPS, member="GetAll",
            signature="s", body=[iface]))
        if reply.message_type == MessageType.ERROR:
            raise RuntimeError(reply.body[0] if reply.body else reply.error_name)
        return {k: v.value for k, v in reply.body[0].items()}

    async def _refresh(self):
        nm = await self._props(NM_PATH, NM)
        online = nm.get("Connectivity") == NM_CONNECTIVITY_FULL
        primary = nm.get("PrimaryConnection", "/")
        if primary in ("/", ""):
            self._set(NetState(online=False))
            return
        active = await self._props(primary, "org.freedesktop.NetworkManager.Connection.Active")
        devices = active.get("Devices", [])
        iface, ssid, nm_metered = "", "", nm.get("Metered", 0)
        if devices:
            dev = await self._props(devices[0], "org.freedesktop.NetworkManager.Device")
            iface = dev.get("Interface", "")
            if dev.get("DeviceType") == NM_DEVICE_TYPE_WIFI:
                ssid = await self._wifi_ssid(devices[0])
        if not ssid:
            ssid = active.get("Id", "")        # profielnaam is meestal gelijk aan de SSID
        kind, metered = classify(iface, ssid, nm_metered, self.home_ssid, self.phone_ssid)
        self._set(NetState(online, kind, metered, iface, ssid))

    async def _wifi_ssid(self, dev_path):
        try:
            w = await self._props(dev_path, "org.freedesktop.NetworkManager.Device.Wireless")
            ap = w.get("ActiveAccessPoint", "/")
            if ap in ("/", ""):
                return ""
            p = await self._props(ap, "org.freedesktop.NetworkManager.AccessPoint")
            return bytes(p.get("Ssid", b"")).decode("utf-8", "replace")
        except Exception:
            return ""


class MockConnectivity(ConnectivityBackend):
    """Demo: de SETTINGS-knop wisselt tussen offline / telefoon (BT) / thuis-wifi."""
    CYCLE = [NetState(), NetState(True, "phone_bt", True, "bnep0", ""),
             NetState(True, "home_wifi", False, "wlan0", "thuis")]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._i = 2
        self.state = self.CYCLE[self._i]
        self.available = True

    def start(self):
        self.state_changed.emit(self.state)

    def cycle(self):
        self._i = (self._i + 1) % len(self.CYCLE)
        self._set(self.CYCLE[self._i])
