"""Netwerkstatus en de (pure, testbare) regels om een verbinding te classificeren."""
from dataclasses import dataclass

KINDS = ("none", "phone_bt", "phone_wifi", "home_wifi", "other")
PHONE_KINDS = ("phone_bt", "phone_wifi")


@dataclass(frozen=True)
class NetState:
    online: bool = False
    kind: str = "none"       # none | phone_bt | phone_wifi | home_wifi | other
    metered: bool = False
    iface: str = ""
    ssid: str = ""

    @property
    def is_phone(self):
        return self.kind in PHONE_KINDS

    @property
    def big_downloads_ok(self):
        """Grote downloads (kaart-updates, hoezen) alleen online, niet-metered en niet via de telefoon."""
        return self.online and not self.metered and not self.is_phone


def classify(iface, ssid, nm_metered, home_ssid="", phone_ssid=""):
    """Bepaal (kind, metered) uit interfacenaam, SSID en NetworkManager's Metered-waarde.

    Telefoonverbindingen zijn ALTIJD metered, ook als NetworkManager iets anders zegt.
    Onbekende wifi-netwerken tellen als 'other' en gebruiken NM's oordeel (1/3 = metered).
    """
    nm_is_metered = nm_metered in (1, 3)
    if iface.startswith("bnep"):
        return "phone_bt", True
    if phone_ssid and ssid == phone_ssid:
        return "phone_wifi", True
    if home_ssid and ssid == home_ssid:
        return "home_wifi", False   # thuis is nooit metered, wat NM ook denkt
    return "other", nm_is_metered
