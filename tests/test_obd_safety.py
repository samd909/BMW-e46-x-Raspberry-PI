import unittest

from bmw.obd.mev9 import (
    PIDS, MEV9Reader, build_frame, extract_pid_data, due_names, xor_checksum,
)
from bmw.safety import block_reason


def reply(payload):
    """Antwoord van de DME: B8 <tester> <dme> LEN payload XOR (adressen omgedraaid)."""
    frame = bytearray([0xB8, 0xF1, 0x12, len(payload)]) + bytearray(payload)
    frame.append(xor_checksum(frame))
    return bytes(frame)


class FrameTests(unittest.TestCase):
    def test_build_frame_rpm_request(self):
        # B8 12 F1 02 01 0C + checksum (B8^12^F1^02^01^0C = 0x54)
        self.assertEqual(build_frame(bytes([0x01, 0x0C])), bytes.fromhex("B8 12 F1 02 01 0C 54"))

    def test_extract_valid_pid_answer(self):
        r = reply(bytes([0x41, 0x0C, 0x1A, 0xF8]))
        self.assertEqual(extract_pid_data(r, 0x0C), bytes([0x1A, 0xF8]))

    def test_extract_rejects_wrong_pid_and_negative_answers(self):
        self.assertIsNone(extract_pid_data(reply(bytes([0x41, 0x0D, 0x10])), 0x0C))
        self.assertIsNone(extract_pid_data(reply(bytes([0x7F, 0x01, 0x12])), 0x0C))
        self.assertIsNone(extract_pid_data(None, 0x0C))
        self.assertIsNone(extract_pid_data(b"\xB8\xF1", 0x0C))


class ConversionTests(unittest.TestCase):
    def conv(self, name, data):
        return PIDS[name][2](bytes(data))

    def test_rpm(self):
        self.assertEqual(self.conv("rpm", [0x1A, 0xF8]), 1726.0)   # 6904 / 4

    def test_temperatures(self):
        self.assertEqual(self.conv("coolant", [0x7B]), 83)         # 123 - 40
        self.assertEqual(self.conv("intake", [0x3C]), 20)

    def test_percentages(self):
        self.assertAlmostEqual(self.conv("throttle", [0xFF]), 100.0)
        self.assertAlmostEqual(self.conv("load", [0x00]), 0.0)

    def test_fuel_trim_is_centered_on_128(self):
        self.assertAlmostEqual(self.conv("stft", [128]), 0.0)
        self.assertAlmostEqual(self.conv("ltft", [192]), 50.0)

    def test_maf_timing_voltage(self):
        self.assertAlmostEqual(self.conv("maf", [0x01, 0x90]), 4.0)    # 400 / 100
        self.assertAlmostEqual(self.conv("timing", [0x90]), 8.0)       # 144/2 - 64
        self.assertAlmostEqual(self.conv("voltage", [0x36, 0xB0]), 14.0)


class PriorityTests(unittest.TestCase):
    def test_fast_pids_are_in_every_cycle(self):
        for cycle in range(1, 12):
            names = due_names(cycle)
            self.assertIn("rpm", names)
            self.assertIn("throttle", names)

    def test_slow_pids_are_rare(self):
        self.assertNotIn("coolant", due_names(1))
        self.assertNotIn("coolant", due_names(3))
        self.assertIn("coolant", due_names(10))

    def test_medium_pids_every_third_cycle(self):
        self.assertIn("load", due_names(3))
        self.assertNotIn("load", due_names(4))


class SafetyTests(unittest.TestCase):
    def test_demo_mode_never_blocks(self):
        self.assertIsNone(block_reason("pinch", None, live=False))
        self.assertIsNone(block_reason("lock", 80, live=False))

    def test_normal_commands_never_blocked(self):
        self.assertIsNone(block_reason("normal", 120, live=True))
        self.assertIsNone(block_reason("normal", None, live=True))

    def test_dangerous_blocked_when_moving(self):
        for risk in ("pinch", "lock", "motion"):
            self.assertIsNotNone(block_reason(risk, 30, live=True))

    def test_dangerous_blocked_when_speed_unknown(self):
        self.assertIsNotNone(block_reason("pinch", None, live=True))

    def test_dangerous_allowed_when_standing_still(self):
        self.assertIsNone(block_reason("lock", 0, live=True))


class FakeReader(MEV9Reader):
    """MEV9Reader zonder seriële poort: alleen de PIDs in `answers` krijgen antwoord."""

    def __init__(self, answers):
        super().__init__("/dev/null")
        self.answers = answers      # pid -> databytes
        self.requested = []

    def read_pid(self, pid):
        self.requested.append(pid)
        return self.answers.get(pid)


class UnsupportedPidTests(unittest.TestCase):
    ANSWERS = {0x0C: bytes([0x1A, 0xF8]), 0x11: bytes([0x80]), 0x05: bytes([0x7B]),
               0x42: bytes([0x36, 0xB0]), 0x2F: bytes([0x80])}   # geen stft/ltft/intake/load/...

    def test_voltage_and_fuel_read_even_when_other_pids_fail(self):
        r = FakeReader(self.ANSWERS)
        r.poll_cycle(0)           # cyclus 0: alle groepen aan de beurt
        self.assertAlmostEqual(r.values["voltage"], 14.0)
        self.assertAlmostEqual(r.values["fuel"], 128 * 100 / 255, places=3)
        self.assertEqual(r.values["coolant"], 83)

    def test_unsupported_pid_is_backed_off(self):
        r = FakeReader(self.ANSWERS)
        for cycle in range(0, 40):
            r.poll_cycle(cycle)
        self.assertGreaterEqual(r.fail_counts["stft"], 3)
        stft_requests = r.requested.count(PIDS["stft"][0])
        self.assertLessEqual(stft_requests, 5)       # niet elke 10e ronde blijven proberen

    def test_discovery_parses_bitmaps_like_the_real_dme(self):
        # echte antwoorden van de MEV9: PID 00 -> BE 1F E8 11, PID 20 -> 80 00 10 00
        r = FakeReader({0x00: bytes([0xBE, 0x1F, 0xE8, 0x11]), 0x20: bytes([0x80, 0x00, 0x10, 0x00])})
        found = r.discover_supported()
        for pid in (0x05, 0x0C, 0x0D, 0x11, 0x20, 0x21, 0x34):
            self.assertIn(pid, found)
        for pid in (0x42, 0x2F, 0x46):
            self.assertNotIn(pid, found)
        r.supported = found
        self.assertEqual(r.unsupported_names(), {"voltage", "fuel", "ambient"})

    def test_unsupported_pids_are_never_requested(self):
        r = FakeReader(self.ANSWERS)
        r.supported = {0x0C, 0x11, 0x05, 0x04, 0x06, 0x07, 0x0D, 0x0E, 0x0F, 0x10, 0x00, 0x20}
        r.poll_cycle(0)
        for pid in (0x42, 0x2F, 0x46):
            self.assertNotIn(pid, r.requested)

    def test_no_answer_to_discovery_means_unknown(self):
        self.assertEqual(FakeReader({}).discover_supported(), set())

    def test_silent_dme_stops_the_round_quickly(self):
        r = FakeReader({})
        self.assertEqual(r.poll_cycle(0), 0)
        self.assertLessEqual(len(r.requested), 2)


if __name__ == "__main__":
    unittest.main()
