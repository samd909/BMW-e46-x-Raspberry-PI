"""BlueZ-backend via D-Bus (dbus-next). Draait in een eigen thread met een asyncio-loop.

Werkt op Raspberry Pi OS en Fedora: praat rechtstreeks met org.bluez op de system bus.
Audio zelf (A2DP) wordt door PipeWire/PulseAudio afgehandeld; dit regelt alleen
koppelen, verbinden en de AVRCP-mediabediening/metadata.
"""
import asyncio
import json
import shutil
import subprocess
import threading
import time
from pathlib import Path

from bmw.media.backend import BluetoothBackend, BtDevice, BtPlayer, BtSnapshot

try:
    from dbus_next import BusType, Message, MessageType, Variant
    from dbus_next.aio import MessageBus
    from dbus_next.service import ServiceInterface, method
    HAVE_DBUS = True
except ImportError:  # pragma: no cover
    HAVE_DBUS = False

BLUEZ = "org.bluez"
ADAPTER = "org.bluez.Adapter1"
DEVICE = "org.bluez.Device1"
PLAYER = "org.bluez.MediaPlayer1"
TRANSPORT = "org.bluez.MediaTransport1"
NETWORK = "org.bluez.Network1"
PROPS = "org.freedesktop.DBus.Properties"

STATE_FILE = Path.home() / ".config" / "bmw-e46" / "bluetooth.json"
PAIRING_WINDOW_S = 180
SCAN_WINDOW_S = 60


def unwrap(v):
    if HAVE_DBUS and isinstance(v, Variant):
        return unwrap(v.value)
    if isinstance(v, dict):
        return {k: unwrap(x) for k, x in v.items()}
    if isinstance(v, list):
        return [unwrap(x) for x in v]
    return v


if HAVE_DBUS:
    class PairingAgent(ServiceInterface):
        """Bevestigt koppelverzoeken automatisch ("just works"), zodat het scherm niets hoeft te vragen."""

        def __init__(self, log):
            super().__init__("org.bluez.Agent1")
            self.log = log

        @method()
        def Release(self):
            pass

        @method()
        def Cancel(self):
            pass

        @method()
        def RequestPinCode(self, device: "o") -> "s":
            return "0000"

        @method()
        def RequestPasskey(self, device: "o") -> "u":
            return 0

        @method()
        def DisplayPasskey(self, device: "o", passkey: "u", entered: "q"):
            pass

        @method()
        def DisplayPinCode(self, device: "o", pincode: "s"):
            pass

        @method()
        def RequestConfirmation(self, device: "o", passkey: "u"):
            self.log(f"Koppelverzoek bevestigd (code {passkey:06d})")

        @method()
        def RequestAuthorization(self, device: "o"):
            self.log("Koppelverzoek toegestaan")

        @method()
        def AuthorizeService(self, device: "o", uuid: "s"):
            pass


AGENT_PATH = "/bmw/agent"


class BluezBackend(BluetoothBackend):
    def __init__(self, adapter_name="BMW E46", auto_connect=True, bt_tether=False, parent=None):
        super().__init__(parent)
        self.bt_tether = bt_tether
        self.wanted_name = adapter_name
        self.auto_connect = auto_connect
        self._loop = None
        self._bus = None
        self._thread = None
        self._objs = {}            # path -> {interface -> {prop -> waarde}}
        self._busy = set()
        self._pos = {}             # player-pad -> (position_ms, stamp)
        self._timers = {}
        self._last_addr = self._load_state().get("last_device")

    # ---------- levenscyclus ----------
    def start(self):
        if not HAVE_DBUS:
            self._publish(error="python-pakket 'dbus-next' ontbreekt (pip install dbus-next)")
            return
        self._thread = threading.Thread(target=self._thread_main, name="bluez", daemon=True)
        self._thread.start()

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
            await self._bus.call(Message(
                destination="org.freedesktop.DBus", path="/org/freedesktop/DBus",
                interface="org.freedesktop.DBus", member="AddMatch", signature="s",
                body=["type='signal',sender='org.bluez'"]))
            self._bus.add_message_handler(self._on_message)
            await self._reload()
        except Exception as e:
            self._publish(error=f"Bluetooth niet beschikbaar: {e}")
            return
        if not self._adapter_path():
            self._publish(error="Geen Bluetooth-adapter gevonden")
            return
        try:
            await self._set_prop(self._adapter_path(), ADAPTER, "Powered", "b", True)
            await self._set_prop(self._adapter_path(), ADAPTER, "Alias", "s", self.wanted_name)
        except Exception as e:
            self.notice.emit(f"Adapter instellen mislukt: {e}")
        await self._register_agent()
        if self.auto_connect:
            self._loop.create_task(self._auto_connect_task())

    async def _register_agent(self):
        try:
            self._bus.export(AGENT_PATH, PairingAgent(self.notice.emit))
            await self._call("/org/bluez", "org.bluez.AgentManager1", "RegisterAgent",
                             "os", [AGENT_PATH, "NoInputNoOutput"])
            await self._call("/org/bluez", "org.bluez.AgentManager1", "RequestDefaultAgent",
                             "o", [AGENT_PATH])
        except Exception as e:
            self.notice.emit(f"Koppel-agent registreren mislukt: {e}")

    async def _reload(self):
        reply = await self._bus.call(Message(
            destination=BLUEZ, path="/", interface="org.freedesktop.DBus.ObjectManager",
            member="GetManagedObjects"))
        if reply.message_type == MessageType.ERROR:
            raise RuntimeError(reply.body[0] if reply.body else reply.error_name)
        self._objs = unwrap(reply.body[0])
        self._rebuild()

    # ---------- D-Bus events ----------
    def _on_message(self, msg):
        if msg.message_type != MessageType.SIGNAL:
            return
        try:
            if msg.member == "InterfacesAdded":
                path, ifaces = msg.body
                for iface, props in unwrap(ifaces).items():
                    self._objs.setdefault(path, {}).setdefault(iface, {}).update(props)
            elif msg.member == "InterfacesRemoved":
                path, ifaces = msg.body
                for iface in ifaces:
                    self._objs.get(path, {}).pop(iface, None)
                if not self._objs.get(path):
                    self._objs.pop(path, None)
            elif msg.member == "PropertiesChanged" and msg.interface == PROPS:
                iface, changed, invalidated = msg.body
                changed = unwrap(changed)
                cur = self._objs.setdefault(msg.path, {}).setdefault(iface, {})
                cur.update(changed)
                for k in invalidated:
                    cur.pop(k, None)
                if iface == PLAYER and "Position" in changed:
                    self._pos[msg.path] = (changed["Position"], time.monotonic())
                if iface == DEVICE:
                    self._device_event(msg.path, changed)
            else:
                return
            self._rebuild()
        except Exception as e:  # een rare melding mag de backend nooit stoppen
            self.notice.emit(f"Bluetooth-event genegeerd: {e}")

    def _device_event(self, path, changed):
        dev = self._objs.get(path, {}).get(DEVICE, {})
        if changed.get("Paired") and not dev.get("Trusted"):
            # net gekoppeld: vertrouwen zodat de telefoon later zelf weer mag verbinden
            self._loop.create_task(self._set_prop(path, DEVICE, "Trusted", "b", True))
        if changed.get("Connected") and self.bt_tether:
            self._loop.create_task(self._tether(path))
        if changed.get("Connected") and dev.get("Address"):
            self._last_addr = dev["Address"]
            self._save_state(last_device=self._last_addr)

    async def _tether(self, path):
        """Internet via Bluetooth (PAN/NAP) van de telefoon. NetworkManager pakt de bnep-interface op."""
        await asyncio.sleep(3)      # Network1 verschijnt pas even na de verbinding
        if NETWORK not in self._objs.get(path, {}):
            return                  # telefoon biedt geen tethering aan
        if self._objs[path][NETWORK].get("Connected"):
            return
        try:
            reply = await self._call(path, NETWORK, "Connect", "s", ["nap"], timeout=30)
            self.notice.emit(f"Bluetooth-internet verbonden ({reply.body[0] if reply.body else 'bnep'})")
        except Exception as e:
            self.notice.emit("Bluetooth-internet niet gelukt: zet op de telefoon "
                             f"Persoonlijke hotspot / Bluetooth-tethering aan ({e})")

    # ---------- snapshot ----------
    def _adapter_path(self):
        return next((p for p, i in self._objs.items() if ADAPTER in i), None)

    def _publish(self, **kw):
        snap = BtSnapshot(**{**self.snapshot.__dict__, **kw})
        self.snapshot = snap
        self.changed.emit()

    def _rebuild(self):
        ap = self._adapter_path()
        adapter = self._objs.get(ap, {}).get(ADAPTER, {}) if ap else {}
        devices = []
        for path, ifaces in self._objs.items():
            d = ifaces.get(DEVICE)
            if not d:
                continue
            addr = d.get("Address", "")
            name = d.get("Alias") or d.get("Name") or addr
            paired = bool(d.get("Paired"))
            # onbekende apparaten alleen tonen als ze echt een naam hebben (geen MAC-adres)
            if not paired and name.replace("-", ":") == addr:
                continue
            devices.append(BtDevice(path, name, addr, paired, bool(d.get("Connected")),
                                    bool(d.get("Trusted")), d.get("Icon", ""), path in self._busy))
        devices.sort(key=lambda x: (not x.connected, not x.paired, x.name.lower()))
        self._publish(
            available=ap is not None, error="" if ap else "Geen Bluetooth-adapter gevonden",
            powered=bool(adapter.get("Powered")), scanning=bool(adapter.get("Discovering")),
            pairing=bool(adapter.get("Discoverable")) and bool(adapter.get("Pairable")),
            adapter_name=adapter.get("Alias", ""), devices=devices,
            player=self._build_player(), volume=self._build_volume())

    def _build_player(self):
        for path, ifaces in self._objs.items():
            p = ifaces.get(PLAYER)
            if not p:
                continue
            dev = self._objs.get(p.get("Device", ""), {}).get(DEVICE, {})
            if dev and not dev.get("Connected"):
                continue
            track = p.get("Track") or {}
            pos, stamp = self._pos.get(path, (p.get("Position", 0), time.monotonic()))
            return BtPlayer(
                status=p.get("Status", "stopped"), title=track.get("Title", ""),
                artist=track.get("Artist", ""), album=track.get("Album", ""),
                duration_ms=int(track.get("Duration", 0) or 0), position_ms=int(pos or 0),
                stamp=stamp, source=p.get("Name", ""),
                device_name=dev.get("Alias") or dev.get("Name", ""))
        return None

    def _transport(self):
        for path, ifaces in self._objs.items():
            if TRANSPORT in ifaces:
                return path, ifaces[TRANSPORT]
        return None, None

    def _build_volume(self):
        _, t = self._transport()
        if t and "Volume" in t:
            return round(int(t["Volume"]) * 100 / 127)
        return self.snapshot.volume

    def _player_path(self):
        player = self._build_player()
        if player is None:
            return None
        return next((p for p, i in self._objs.items() if PLAYER in i
                     and self._objs.get(i[PLAYER].get("Device", ""), {}).get(DEVICE, {}).get("Connected", True)), None)

    # ---------- aanroepen vanuit de UI ----------
    def _submit(self, coro):
        if not self._loop or not self._loop.is_running():
            coro.close()
            return
        fut = asyncio.run_coroutine_threadsafe(coro, self._loop)
        fut.add_done_callback(self._report)

    def _report(self, fut):
        try:
            fut.result()
        except Exception as e:
            self.notice.emit(f"Bluetooth: {e}")

    async def _call(self, path, iface, member, sig="", body=None, timeout=30):
        reply = await asyncio.wait_for(self._bus.call(Message(
            destination=BLUEZ, path=path, interface=iface, member=member,
            signature=sig, body=body or [])), timeout)
        if reply.message_type == MessageType.ERROR:
            raise RuntimeError(reply.body[0] if reply.body else reply.error_name)
        return reply

    async def _set_prop(self, path, iface, prop, sig, value):
        await self._call(path, PROPS, "Set", "ssv", [iface, prop, Variant(sig, value)])

    def _mark_busy(self, path, on):
        (self._busy.add if on else self._busy.discard)(path)
        self._rebuild()

    def connect_device(self, path):
        async def go():
            self._mark_busy(path, True)
            try:
                await self._call(path, DEVICE, "Connect", timeout=40)
            finally:
                self._mark_busy(path, False)
        self._submit(go())

    def disconnect_device(self, path):
        self._submit(self._call(path, DEVICE, "Disconnect"))

    def forget_device(self, path):
        async def go():
            ap = self._adapter_path()
            if self._objs.get(path, {}).get(DEVICE, {}).get("Connected"):
                await self._call(path, DEVICE, "Disconnect")
            await self._call(ap, ADAPTER, "RemoveDevice", "o", [path])
        self._submit(go())

    def pair_device(self, path):
        async def go():
            self._mark_busy(path, True)
            try:
                await self._call(path, DEVICE, "Pair", timeout=60)
                await self._set_prop(path, DEVICE, "Trusted", "b", True)
                await self._call(path, DEVICE, "Connect", timeout=40)
            finally:
                self._mark_busy(path, False)
        self._submit(go())

    def set_scanning(self, on):
        async def go():
            ap = self._adapter_path()
            await self._call(ap, ADAPTER, "StartDiscovery" if on else "StopDiscovery")
            if on:
                self._arm("scan", SCAN_WINDOW_S, lambda: self.set_scanning(False))
        self._submit(go())

    def set_pairing_mode(self, on):
        async def go():
            ap = self._adapter_path()
            if on:
                await self._set_prop(ap, ADAPTER, "Pairable", "b", True)
                await self._set_prop(ap, ADAPTER, "DiscoverableTimeout", "u", PAIRING_WINDOW_S)
                await self._set_prop(ap, ADAPTER, "Discoverable", "b", True)
                self._arm("pair", PAIRING_WINDOW_S, lambda: self.set_pairing_mode(False))
            else:
                await self._set_prop(ap, ADAPTER, "Discoverable", "b", False)
        self._submit(go())

    def _arm(self, key, seconds, fn):
        old = self._timers.pop(key, None)
        if old:
            old.cancel()
        self._timers[key] = self._loop.call_later(seconds, fn)

    def play_pause(self):
        p = self._build_player()
        path = self._player_path()
        if path:
            self._submit(self._call(path, PLAYER, "Pause" if p and p.status == "playing" else "Play"))

    def next(self):
        path = self._player_path()
        if path:
            self._submit(self._call(path, PLAYER, "Next"))

    def previous(self):
        path = self._player_path()
        if path:
            self._submit(self._call(path, PLAYER, "Previous"))

    def set_volume(self, percent):
        percent = max(0, min(100, int(percent)))
        tpath, t = self._transport()
        if tpath:
            self._submit(self._set_prop(tpath, TRANSPORT, "Volume", "q", round(percent * 127 / 100)))
        elif shutil.which("wpctl"):
            subprocess.Popen(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{percent}%"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._publish(volume=percent)

    # ---------- onthouden welke telefoon het laatst verbonden was ----------
    @staticmethod
    def _load_state():
        try:
            return json.loads(STATE_FILE.read_text())
        except (OSError, ValueError):
            return {}

    def _save_state(self, **kw):
        try:
            STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            STATE_FILE.write_text(json.dumps({**self._load_state(), **kw}))
        except OSError:
            pass

    async def _auto_connect_task(self):
        """Na het opstarten de laatst gebruikte telefoon proberen te verbinden."""
        for _ in range(4):
            await asyncio.sleep(5)
            if any(i.get(DEVICE, {}).get("Connected") for i in self._objs.values()):
                return
            target = next((p for p, i in self._objs.items()
                           if i.get(DEVICE, {}).get("Address") == self._last_addr
                           and i[DEVICE].get("Paired")), None)
            if not target:
                return
            try:
                await self._call(target, DEVICE, "Connect", timeout=20)
                return
            except Exception:
                continue
