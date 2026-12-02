import unittest

from bmw.bus.kbus import FrameParser, frame_bytes, GROUPS
from bmw.bus.kbus_messages import checksum, decode, parse_frame, describe

# Voorbeeldframes (met checksum) uit de bestaande payloads in GROUPS
VOL_UP = frame_bytes("50 04 68 32 11")   # MFL -> RAD volume +
VOL_DOWN = frame_bytes("50 04 68 32 10")
WINDOW = frame_bytes("3F 05 00 0C 52 01")


class ChecksumTests(unittest.TestCase):
    def test_xor_checksum_known_value(self):
        # 50 ^ 04 ^ 68 ^ 32 ^ 11 = 0x...  (handmatig: 50^04=54, ^68=3C, ^32=0E, ^11=1F)
        self.assertEqual(VOL_UP, bytes.fromhex("50 04 68 32 11 1F"))

    def test_xor_over_whole_frame_is_zero(self):
        for f in (VOL_UP, VOL_DOWN, WINDOW):
            self.assertEqual(checksum(f), 0)

    def test_all_group_commands_are_valid_frames(self):
        for cmds in GROUPS.values():
            for name, payload, _risk in cmds:
                frame_bytes(payload)  # mag niet falen
                parse_frame(frame_bytes(payload))

    def test_frame_bytes_rejects_wrong_length(self):
        with self.assertRaises(ValueError):
            frame_bytes("50 09 68 32 11")
        with self.assertRaises(ValueError):
            frame_bytes("50 04 68")


class ParserTests(unittest.TestCase):
    def test_single_frame(self):
        p = FrameParser()
        self.assertEqual(p.feed(VOL_UP, now=0.0), [VOL_UP])

    def test_two_frames_in_one_chunk(self):
        p = FrameParser()
        self.assertEqual(p.feed(VOL_UP + WINDOW, now=0.0), [VOL_UP, WINDOW])

    def test_frame_split_over_chunks(self):
        p = FrameParser()
        self.assertEqual(p.feed(VOL_UP[:3], now=0.00), [])
        self.assertEqual(p.feed(VOL_UP[3:], now=0.01), [VOL_UP])

    def test_resync_after_noise(self):
        p = FrameParser()
        out = p.feed(b"\xAA\x01" + VOL_UP, now=0.0)
        self.assertEqual(out, [VOL_UP])
        self.assertGreater(p.dropped, 0)

    def test_bad_checksum_is_dropped_but_next_frame_survives(self):
        bad = bytearray(VOL_UP)
        bad[-1] ^= 0xFF
        p = FrameParser()
        self.assertEqual(p.feed(bytes(bad) + WINDOW, now=0.0), [WINDOW])

    def test_half_frame_is_discarded_after_gap(self):
        p = FrameParser()
        p.feed(VOL_UP[:3], now=0.0)
        # veel later begint een nieuw, compleet frame: oud stukje mag er niet tussen zitten
        self.assertEqual(p.feed(WINDOW, now=5.0), [WINDOW])

    def test_absurd_length_byte_does_not_stall(self):
        p = FrameParser()
        self.assertEqual(p.feed(b"\x50\xFF" + VOL_UP, now=0.0), [VOL_UP])


class DecodeTests(unittest.TestCase):
    def test_parse_frame_fields(self):
        f = parse_frame(VOL_UP)
        self.assertEqual((f.src, f.dst, f.cmd), (0x50, 0x68, 0x32))
        self.assertEqual(f.data, bytes([0x32, 0x11]))

    def test_parse_frame_rejects_bad_checksum(self):
        bad = bytearray(VOL_UP)
        bad[-1] ^= 0x01
        with self.assertRaises(ValueError):
            parse_frame(bytes(bad))

    def test_volume_decoded(self):
        self.assertEqual(describe(parse_frame(VOL_UP)), "VOL+")
        self.assertEqual(describe(parse_frame(VOL_DOWN)), "VOL-")

    def test_log_line_has_names_and_text(self):
        line = decode(VOL_UP)
        self.assertIn("MFL→RAD", line)
        self.assertIn("VOL+", line)

    def test_unknown_frame_still_logged(self):
        line = decode(WINDOW)
        self.assertTrue(line.startswith("RX 3F→00"))

    def test_invalid_frame_marked(self):
        self.assertIn("ONGELDIG", decode(b"\x50\x04\x68\x32\x11\x00"))

    # TODO verifiëren: knop-mapping (next/prev) is een aanname, test legt alleen vast
    # dat een knop-event overal netjes als tekst terugkomt zodat sniff-mode het toont.
    def test_button_event_is_described(self):
        frame = frame_bytes("50 04 68 3B 01")
        text = describe(parse_frame(frame))
        self.assertIn("(druk)", text)


if __name__ == "__main__":
    unittest.main()
