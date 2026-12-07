import json
import tempfile
import unittest
from pathlib import Path

from bmw.nav.gps import DEMO_LOOP, parse_tpv, walk
from bmw.nav.mapdata import find_pmtiles
from bmw.ui.nav.localserver import parse_range, safe_join


class Tpv(unittest.TestCase):
    def test_fix(self):
        p = parse_tpv(json.dumps({"class": "TPV", "mode": 3, "lat": 51.44, "lon": 5.47, "speed": 10, "track": 90}))
        self.assertTrue(p.fix)
        self.assertAlmostEqual(p.speed_kmh, 36.0)
        self.assertEqual(p.heading, 90)

    def test_no_fix(self):
        self.assertFalse(parse_tpv('{"class":"TPV","mode":1}').fix)
        self.assertFalse(parse_tpv('{"class":"TPV","mode":3}').fix)      # lat/lon ontbreken

    def test_other_classes_and_garbage(self):
        self.assertIsNone(parse_tpv('{"class":"SKY"}'))
        self.assertIsNone(parse_tpv("geen json"))


class Walk(unittest.TestCase):
    def test_start_and_loop(self):
        (lat, lon), _ = walk(DEMO_LOOP, 10, 0)
        self.assertAlmostEqual(lat, DEMO_LOOP[0][0])
        self.assertAlmostEqual(lon, DEMO_LOOP[0][1])

    def test_moves_and_stays_near_route(self):
        (lat, lon), heading = walk(DEMO_LOOP, 12.5, 30)
        self.assertTrue(51.43 < lat < 51.45 and 5.46 < lon < 5.50)
        self.assertTrue(0 <= heading < 360)


class Range(unittest.TestCase):
    def test_ranges(self):
        self.assertEqual(parse_range("bytes=0-99", 1000), (0, 99))
        self.assertEqual(parse_range("bytes=900-", 1000), (900, 999))
        self.assertEqual(parse_range("bytes=-100", 1000), (900, 999))
        self.assertEqual(parse_range("bytes=0-5000", 1000), (0, 999))     # afkappen op bestandsgrootte
        self.assertIsNone(parse_range("bytes=2000-3000", 1000))
        self.assertIsNone(parse_range("bytes=0-1,5-6", 1000))
        self.assertIsNone(parse_range(None, 1000))


class SafeJoin(unittest.TestCase):
    def test_traversal_blocked(self):
        root = Path(tempfile.mkdtemp())
        (root / "a.txt").write_text("x")
        self.assertEqual(safe_join(root, "a.txt"), (root / "a.txt").resolve())
        self.assertIsNone(safe_join(root, "../etc/passwd"))
        self.assertIsNone(safe_join(root, "/../../etc/passwd"))

    def test_symlink_escape_blocked(self):
        root = Path(tempfile.mkdtemp())
        outside = Path(tempfile.mkdtemp())
        (outside / "geheim").write_text("x")
        (root / "link").symlink_to(outside)
        self.assertIsNone(safe_join(root, "link/geheim"))


class MapData(unittest.TestCase):
    def test_current_symlink_and_preference(self):
        data = Path(tempfile.mkdtemp())
        v = data / "mapdata" / "versions" / "2026-12"
        v.mkdir(parents=True)
        (v / "zzz.pmtiles").write_text("x")
        (data / "mapdata" / "current").symlink_to("versions/2026-12")
        self.assertEqual(find_pmtiles(data).name, "zzz.pmtiles")
        (v / "nl.pmtiles").write_text("x")
        self.assertEqual(find_pmtiles(data).name, "nl.pmtiles")

    def test_missing(self):
        self.assertIsNone(find_pmtiles(tempfile.mkdtemp()))


if __name__ == "__main__":
    unittest.main()
