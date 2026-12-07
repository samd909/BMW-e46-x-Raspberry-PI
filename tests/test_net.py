import json
import tempfile
import unittest
from pathlib import Path

from bmw.net.data_budget import DataBudget, MB, NullFirewall, counter_delta, desired_firewall
from bmw.net.state import NetState, classify


class Classify(unittest.TestCase):
    def test_bluetooth_is_phone_and_metered(self):
        self.assertEqual(classify("bnep0", "", 2), ("phone_bt", True))   # ook als NM 'niet metered' zegt

    def test_phone_hotspot_ssid(self):
        self.assertEqual(classify("wlan0", "MijnTelefoon", 2, "Thuis", "MijnTelefoon"), ("phone_wifi", True))

    def test_home_wifi_never_metered(self):
        self.assertEqual(classify("wlan0", "Thuis", 1, "Thuis", "MijnTelefoon"), ("home_wifi", False))

    def test_unknown_network_follows_nm(self):
        self.assertEqual(classify("eth0", "", 1), ("other", True))
        self.assertEqual(classify("eth0", "", 4), ("other", False))

    def test_empty_ssids_do_not_match_everything(self):
        self.assertEqual(classify("wlan0", "", 0, "", "")[0], "other")


class BigDownloads(unittest.TestCase):
    def test_only_online_unmetered_non_phone(self):
        self.assertTrue(NetState(True, "home_wifi", False).big_downloads_ok)
        self.assertFalse(NetState(True, "phone_bt", True).big_downloads_ok)
        self.assertFalse(NetState(True, "phone_wifi", False).big_downloads_ok)   # ook niet als metered ontbreekt
        self.assertFalse(NetState(True, "other", True).big_downloads_ok)
        self.assertFalse(NetState(False, "home_wifi", False).big_downloads_ok)
        self.assertFalse(NetState().big_downloads_ok)


class Counters(unittest.TestCase):
    def test_delta(self):
        self.assertEqual(counter_delta(100, 150), 50)
        self.assertEqual(counter_delta(None, 70), 70)
        self.assertEqual(counter_delta(500, 20), 20)    # interface opnieuw aangemaakt

    def test_policy(self):
        self.assertEqual(desired_firewall("small", False), "apply")
        self.assertEqual(desired_firewall("small", True), "close")
        self.assertEqual(desired_firewall("off", False), "close")


class Budget(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.sysnet = self.tmp / "net"
        self.now = 1_800_000_000.0     # 2027-01-15
        self.fw = NullFirewall()

    def set_counters(self, iface, rx, tx):
        d = self.sysnet / iface / "statistics"
        d.mkdir(parents=True, exist_ok=True)
        (d / "rx_bytes").write_text(str(rx))
        (d / "tx_bytes").write_text(str(tx))

    def make(self, cap_mb=1, mode="small"):
        return DataBudget(cap_mb, mode, self.fw, self.tmp / "usage.json", self.tmp / "prefs.json",
                          self.sysnet, lambda: self.now)

    def test_counts_and_persists(self):
        b = self.make(cap_mb=10)
        self.set_counters("bnep0", 1000, 500)
        b.sample("bnep0")
        self.set_counters("bnep0", 3000, 1500)
        b.sample("bnep0")
        self.assertEqual(b.used_bytes, 4500)
        self.assertEqual(self.make(cap_mb=10).used_bytes, 4500)     # na herstart
        b2 = self.make(cap_mb=10)
        b2.sample("bnep0")                                          # zelfde tellers: niets erbij
        self.assertEqual(b2.used_bytes, 4500)

    def test_cap_closes_firewall_once(self):
        b = self.make(cap_mb=1)
        hits = []
        b.cap_reached.connect(lambda: hits.append(1))
        self.set_counters("bnep0", 100, 100)
        b.sample("bnep0")
        self.assertEqual(self.fw.last, "apply")
        self.set_counters("bnep0", 2 * MB, 100)
        b.sample("bnep0")
        self.assertEqual(self.fw.last, "close")
        self.set_counters("bnep0", 3 * MB, 100)
        b.sample("bnep0")
        self.assertEqual(hits, [1])
        self.assertFalse(b.phone_data_allowed)

    def test_new_month_resets(self):
        b = self.make(cap_mb=1)
        self.set_counters("bnep0", 2 * MB, 0)
        b.sample("bnep0")
        self.assertTrue(b.capped)
        self.now += 40 * 86400
        self.assertFalse(b.capped)
        self.assertEqual(b.used_bytes, 0)

    def test_mode_persists_and_off_closes(self):
        b = self.make(mode="small")
        b.set_mode("off")
        self.assertEqual(self.fw.last, "close")
        self.assertEqual(json.loads((self.tmp / "prefs.json").read_text())["phone_data_mode"], "off")
        self.assertEqual(self.make(mode="small").mode, "off")

    def test_missing_interface_is_ignored(self):
        b = self.make()
        b.sample("bnep9")
        self.assertEqual(b.used_bytes, 0)


if __name__ == "__main__":
    unittest.main()
