import time
import types
import unittest
from unittest import mock

from bmw.bus import kbus
from bmw.bus.kbus import KBusManager, frame_bytes

VOL_UP = frame_bytes("50 04 68 32 11")


class FakeSerial:
    """Eerste instantie 'verliest de USB-kabel' bij de eerste read; latere instanties werken."""
    created = []

    def __init__(self, *args, **kwargs):
        self.index = len(FakeSerial.created)
        FakeSerial.created.append(self)
        self.is_open = True
        self.in_waiting = 0
        self.written = []
        self._sent_frame = False

    def read(self, n=1):
        if not self.is_open:
            raise OSError("poort dicht")
        if self.index == 0:
            raise OSError("USB eruit")
        if not self._sent_frame:
            self._sent_frame = True
            return VOL_UP
        time.sleep(0.01)
        return b""

    def write(self, data):
        self.written.append(bytes(data))

    def flush(self):
        pass

    def close(self):
        self.is_open = False


def wait_for(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


class ReconnectTests(unittest.TestCase):
    def setUp(self):
        FakeSerial.created = []
        fake_module = types.SimpleNamespace(Serial=FakeSerial)
        patcher = mock.patch.object(kbus, "serial", fake_module)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.mgr = KBusManager()
        self.mgr.RECONNECT_INTERVAL = 0.2
        self.addCleanup(self.mgr.shutdown)

    def test_recovers_after_usb_loss_and_reads_frames(self):
        self.mgr.connect("fake", 9600)
        self.assertTrue(wait_for(lambda: len(FakeSerial.created) >= 2), "geen nieuwe poort geopend")
        self.assertTrue(wait_for(lambda: self.mgr.state == "ONLINE"))
        lines = []
        self.assertTrue(wait_for(lambda: not self.mgr.rx_queue.empty()))
        while not self.mgr.rx_queue.empty():
            lines.append(self.mgr.rx_queue.get_nowait())
        text = "\n".join(lines)
        self.assertIn("verbinding weg", text)
        self.assertIn("opnieuw verbonden", text)
        self.assertIn("VOL+", text)   # frame na herstel is gedecodeerd

    def test_live_send_is_refused_while_offline(self):
        ok, msg = self.mgr.send("3F 05 00 0C 52 01", live=True)
        self.assertFalse(ok)
        self.assertEqual(self.mgr.tx_queue.qsize(), 0)

    def test_demo_send_never_touches_the_bus(self):
        self.mgr.connect("fake", 9600)
        ok, msg = self.mgr.send("3F 05 00 0C 52 01", live=False)
        self.assertTrue(ok)
        self.assertTrue(msg.startswith("DEMO"))
        time.sleep(0.1)
        self.assertTrue(all(not s.written for s in FakeSerial.created))

    def test_live_send_is_written_by_io_thread(self):
        self.mgr.connect("fake", 9600)
        self.assertTrue(wait_for(lambda: self.mgr.state == "ONLINE" and len(FakeSerial.created) >= 2))
        ok, _ = self.mgr.send("3F 05 00 0C 52 01", live=True)
        self.assertTrue(ok)
        expected = frame_bytes("3F 05 00 0C 52 01")
        self.assertTrue(wait_for(lambda: any(expected in s.written for s in FakeSerial.created)))

    def test_close_stops_thread_from_reconnecting(self):
        self.mgr.connect("fake", 9600)
        self.mgr.close()
        time.sleep(0.6)
        self.assertEqual(self.mgr.state, "OFF")
        self.assertFalse(self.mgr.active)


if __name__ == "__main__":
    unittest.main()
