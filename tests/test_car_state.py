import unittest

from bmw.bus.car_state import CarState, apply_frame, describe_state, volume_step
from bmw.bus.kbus import frame_bytes
from bmw.bus.kbus_messages import decode, parse_frame


def frame(hex_payload):
    return parse_frame(frame_bytes(hex_payload))


class Doors(unittest.TestCase):
    def test_all_closed(self):
        s = apply_frame(CarState(), frame("00 05 BF 7A 00 00"))
        self.assertFalse(s.anything_open)

    def test_driver_door_and_trunk(self):
        s = apply_frame(CarState(), frame("00 05 BF 7A 01 40"))
        self.assertTrue(s.fl and s.trunk)
        self.assertFalse(s.fr or s.rl or s.rr or s.hood)
        self.assertEqual(s.open_names(), ["bestuurder", "kofferbak"])

    def test_close_resets(self):
        opened = apply_frame(CarState(), frame("00 05 BF 7A 0F 60"))
        self.assertTrue(all([opened.fl, opened.fr, opened.rl, opened.rr, opened.hood, opened.trunk]))
        self.assertFalse(apply_frame(opened, frame("00 05 BF 7A 00 00")).anything_open)

    def test_short_or_foreign_frames_ignored(self):
        base = CarState(fl=True)
        self.assertEqual(apply_frame(base, frame("00 04 BF 7A 00")), base)      # te kort
        self.assertEqual(apply_frame(base, frame("3F 05 BF 7A 00 00")), base)   # niet van GM


class Temp(unittest.TestCase):
    def test_positive_and_negative(self):
        self.assertEqual(apply_frame(CarState(), frame("80 05 BF 19 08 58")).outside_c, 8.0)
        self.assertEqual(apply_frame(CarState(), frame("80 05 BF 19 FD 58")).outside_c, -3.0)

    def test_keeps_doors(self):
        s = apply_frame(CarState(fl=True), frame("80 05 BF 19 10 58"))
        self.assertTrue(s.fl)
        self.assertEqual(s.outside_c, 16.0)


class Volume(unittest.TestCase):
    def test_mfl_buttons(self):
        self.assertEqual(volume_step(frame("50 04 68 32 11")), 1)
        self.assertEqual(volume_step(frame("50 04 68 32 10")), -1)

    def test_other_frames_are_not_volume(self):
        self.assertEqual(volume_step(frame("50 04 68 3B 01")), 0)
        self.assertEqual(volume_step(frame("3F 04 68 32 11")), 0)    # niet van de MFL
        self.assertEqual(volume_step(frame("50 04 C8 32 11")), 0)    # niet naar de radio


class Log(unittest.TestCase):
    def test_decoded_for_sniff_log(self):
        self.assertIn("open: bestuurder", decode(frame_bytes("00 05 BF 7A 01 00")))
        self.assertIn("buiten 8°C", decode(frame_bytes("80 05 BF 19 08 58")))
        self.assertIn("VOL+", decode(frame_bytes("50 04 68 32 11")))


if __name__ == "__main__":
    unittest.main()
