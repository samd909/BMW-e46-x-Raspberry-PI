#!/usr/bin/env python3
"""K-Bus laag: framing, TX-wachtrij en automatische reconnect.

Eén I/O-thread bezit de seriële poort: hij leest, parst frames en verstuurt
de TX-wachtrij. De GUI blokkeert dus nooit op de bus.
"""
import queue
import threading
import time

try:
    import serial
except ImportError:
    serial = None

from bmw.bus.kbus_messages import checksum, decode

GROUPS = {
    'Ramen': [
        ('Linksvoor OPEN', '3F 05 00 0C 52 01', 'normal'),
        ('Linksvoor DICHT', '3F 05 00 0C 53 01', 'pinch'),
        ('Rechtsvoor OPEN', '3F 05 00 0C 54 01', 'normal'),
        ('Rechtsvoor DICHT', '3F 05 00 0C 55 01', 'pinch'),
    ],
    'Portieren': [
        ('VERGRENDEL', '3F 05 00 0C 34 01', 'lock'),
        ('CV OMSCHAKELEN*', '3F 05 00 0C 03 01', 'lock'),
        ('KOFFERBAK', '3F 05 00 0C 02 01', 'lock'),
    ],
    'Verlichting': [
        ('INTERIEURLICHT*', '3F 05 00 0C 01 01', 'normal'),
        ('ALARMVERLICHTING*', '3F 05 00 0C 75 01', 'normal'),
        ('STADSLICHT*', '3F 0B BF 0C 00 00 00 00 7A 48 0A 06', 'normal'),
        ('MISTLAMPEN*', '3F 0B BF 0C 00 00 00 00 00 00 01 06', 'normal'),
        ('FOLLOW-ME-HOME*', '3F 0B BF 0C 00 00 80 00 00 00 00 06', 'normal'),
    ],
    'Overig': [
        ('WISSER*', '3F 05 00 0C 49 01', 'motion'),
        ('SPROEIER*', '3F 05 00 0C 62 01', 'motion'),
        ('VOL + (MFL)*', '50 04 68 32 11', 'normal'),
        ('VOL - (MFL)*', '50 04 68 32 10', 'normal'),
        ('R/T (MFL)*', '50 04 68 3B 02', 'normal'),  # TODO verifiëren: waarschijnlijk niet de echte R/T-code
    ],
}


def frame_bytes(data):
    """Hex-tekst zonder checksum -> bytes met checksum. ValueError bij verkeerde lengte."""
    b = bytes.fromhex(data)
    if len(b) < 4 or b[1] != len(b) - 1:
        raise ValueError('K-Bus lengte incorrect')
    return b + bytes([checksum(b)])


class FrameParser:
    """Zet een bytestroom om in complete, geldige frames (sync op lengte + XOR)."""

    MIN_TOTAL = 5      # SRC LEN DST CMD XOR
    MAX_TOTAL = 64
    GAP = 0.1          # na zoveel seconden stilte is een half frame afgebroken

    def __init__(self):
        self.buf = bytearray()
        self.dropped = 0   # aantal weggegooide (ruis)bytes
        self._last = 0.0

    def _next_valid_start(self):
        """Offset (>= 1) van het eerste complete frame met geldige checksum, anders 1."""
        n = len(self.buf)
        for i in range(1, n - 1):
            total = self.buf[i + 1] + 2
            if self.MIN_TOTAL <= total <= self.MAX_TOTAL and i + total <= n \
                    and checksum(self.buf[i:i + total]) == 0:
                return i
        return 1

    def feed(self, data, now=None):
        now = time.monotonic() if now is None else now
        if self.buf and now - self._last > self.GAP:
            self.dropped += len(self.buf)
            self.buf.clear()
        self._last = now
        self.buf.extend(data)

        frames = []
        while len(self.buf) >= 2:
            total = self.buf[1] + 2
            if total < self.MIN_TOTAL or total > self.MAX_TOTAL:
                del self.buf[0]
                self.dropped += 1
                continue
            if len(self.buf) < total:
                break
            if checksum(self.buf[:total]) != 0:
                # Slecht frame: spring naar het eerstvolgende complete, geldige frame
                # (anders zou een verzonnen lengte het volgende goede frame inslikken).
                skip = self._next_valid_start()
                del self.buf[:skip]
                self.dropped += skip
                continue
            frames.append(bytes(self.buf[:total]))
            del self.buf[:total]
        return frames


class KBusManager:
    RECONNECT_INTERVAL = 2.0   # seconden tussen herstelpogingen
    BUS_IDLE = 0.025           # wacht zolang de bus bezig is
    BUS_WAIT_MAX = 0.25

    def __init__(self):
        self.ser = None
        self.lock = threading.Lock()
        self.rx_queue = queue.Queue()                # logregels voor de UI
        self.frame_queue = queue.Queue(maxsize=256)  # geldige ruwe frames voor andere onderdelen
        self.tx_queue = queue.Queue()
        self.parser = FrameParser()
        self.running = True
        self.last_rx = 0.0
        self.state = "OFF"          # OFF / ONLINE / RECONNECTING
        self.port = None
        self.baud = 9600
        self.check_echo = False     # TODO verifiëren: echoot jouw adapter eigen bytes?
        self._want = False
        self._thread = None

    @property
    def active(self):
        """True zolang de gebruiker verbonden wil zijn (ook tijdens herstel)."""
        return self._want

    # --- verbinden ---
    def _open(self, port, baud):
        if serial is None:
            raise RuntimeError("pyserial is niet geïnstalleerd.")
        return serial.Serial(port, baud, bytesize=8, parity='E', stopbits=1,
                             timeout=0.05, write_timeout=0.4)

    def connect(self, port, baud=9600):
        self.close()
        ser = self._open(port, baud)   # laat de fout naar de UI doorlopen
        with self.lock:
            self.ser, self.port, self.baud = ser, port, baud
            self._want = True
            self.state = "ONLINE"
        self.parser = FrameParser()
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def close(self):
        with self.lock:
            self._want = False
            ser, self.ser = self.ser, None
            self.state = "OFF"
        self._clear_tx()
        if ser:
            try:
                ser.close()
            except Exception:
                pass

    def shutdown(self):
        self.running = False
        self.close()
        if self._thread:
            self._thread.join(timeout=1.0)

    def _clear_tx(self):
        while True:
            try:
                self.tx_queue.get_nowait()
            except queue.Empty:
                return

    # --- I/O-thread ---
    def _run(self):
        while self.running:
            with self.lock:
                want, ser = self._want, self.ser
            if not want:
                time.sleep(0.1)
                continue
            if ser is None:
                self._try_reconnect()
                continue
            try:
                n = ser.in_waiting or 1
                data = ser.read(n)
                if data:
                    self._on_rx(data)
                self._drain_tx(ser)
            except Exception as e:
                with self.lock:
                    deliberate = (not self._want) or (ser is not self.ser)
                if not deliberate:
                    self._drop_connection(ser, e)

    def _on_rx(self, data):
        self.last_rx = time.monotonic()
        for raw in self.parser.feed(data):
            self.rx_queue.put(decode(raw))
            try:
                self.frame_queue.put_nowait(raw)
            except queue.Full:
                pass

    def _drop_connection(self, ser, err):
        with self.lock:
            if ser is self.ser:
                self.ser = None
                self.state = "RECONNECTING"
        try:
            ser.close()
        except Exception:
            pass
        self._clear_tx()   # nooit oude commando's laten uitvoeren na herstel
        self.parser = FrameParser()
        self.rx_queue.put(f"K-Bus verbinding weg ({err}); opnieuw proberen...")

    def _try_reconnect(self):
        deadline = time.monotonic() + self.RECONNECT_INTERVAL
        while self.running and self._want and time.monotonic() < deadline:
            time.sleep(0.1)
        if not (self.running and self._want):
            return
        try:
            ser = self._open(self.port, self.baud)
        except Exception:
            return
        with self.lock:
            if self._want and self.ser is None:
                self.ser = ser
                self.state = "ONLINE"
                ser = None
        if ser is not None:
            ser.close()
        else:
            self.rx_queue.put(f"K-Bus opnieuw verbonden: {self.port}")

    def _drain_tx(self, ser):
        while True:
            try:
                data, repeat, interval = self.tx_queue.get_nowait()
            except queue.Empty:
                return
            for i in range(repeat):
                waited = 0.0
                while time.monotonic() - self.last_rx < self.BUS_IDLE and waited < self.BUS_WAIT_MAX:
                    time.sleep(0.005)
                    waited += 0.005
                try:
                    ser.write(data)
                    ser.flush()
                except Exception as e:
                    self.rx_queue.put(f"TX fout: {e}")
                    raise
                msg = f"TX ({i + 1}/{repeat}) {data.hex(' ').upper()}"
                if self.check_echo:
                    echo = ser.read(len(data))
                    if echo != data:
                        msg += "  ! echo komt niet overeen (botsing?)"
                self.rx_queue.put(msg)
                if i < repeat - 1:
                    time.sleep(interval)

    # --- verzenden (vanuit de GUI; blokkeert nooit) ---
    def send(self, payload, live=False, repeat=1, interval=0.05):
        """Zet een commando in de TX-wachtrij. Zonder live=True gebeurt er niets op de bus."""
        try:
            data = frame_bytes(payload)
        except ValueError as e:
            return False, f"ONGELDIG frame: {e}"

        if not live:
            return True, f"DEMO {data.hex(' ').upper()}"
        if self.state != "ONLINE":
            return False, "K-Bus niet verbonden: commando niet verstuurd"
        self.tx_queue.put((data, repeat, interval))
        return True, f"TX wachtrij {data.hex(' ').upper()}"
