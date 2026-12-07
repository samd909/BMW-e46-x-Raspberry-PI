# Navigatie (NAVI-tab) — stand van zaken

Uitgevoerd uit `plan_3.md`: **Fase 0, 1 en 2**. Fase 3 t/m 6 (kaartdata-fabriek, updater, route/stem, bestemming
van de telefoon) zijn nog niet gebouwd.

## Kaartdata plaatsen (handmatig, Fase 1)

De NAVI-tab leest `<data_dir>/mapdata/current/*.pmtiles` (`nl.pmtiles` heeft voorrang; `current` is een symlink naar
`versions/<versie>/`). Pak een Protomaps-basemap-extract voor Nederland (PMTiles, Protomaps-schema) en zet hem zo neer:

```
/home/pi/bmw-data/mapdata/versions/handmatig/nl.pmtiles
ln -sfn versions/handmatig /home/pi/bmw-data/mapdata/current
```

`data_dir` staat in `config.toml` (of `python main.py --data-dir <map>`). Zonder kaart toont de tab
"KAART NOG NIET GEÏNSTALLEERD"; een kaart die later verschijnt wordt binnen 5 s opgepakt.
De kaartstijl (`bmw/ui/nav/web/style.js`) volgt het Protomaps-schema; controleer hem met een echt extract.

## GPS

`GpsService` praat met **gpsd** (`gpsd_host` in `[nav]`). Op de Pi: `sudo apt install gpsd gpsd-clients`, en zet
`DEVICES="/dev/ttyACM0"` in `/etc/default/gpsd`. In `--demo` rijdt `MockGps` een rondje door Eindhoven.
Aanrader (nog niet getest): een USB u-blox 7/8-ontvanger, bv. VK-162, antenne op het dashboard of tegen de voorruit.

## Netwerk (Fase 2)

* `bmw/net/connectivity.py` leest NetworkManager via D-Bus (geen eigen pings → kost geen data) en meldt
  `NetState(online, kind, metered)`. Kinds: `phone_bt`, `phone_wifi`, `home_wifi`, `other`, `none`.
  Telefoonverbindingen zijn altijd metered.
* Bluetooth-tethering: zodra de telefoon verbonden is probeert `bluez.py` `org.bluez.Network1.Connect("nap")`
  (alleen als `bt_tether = true` en telefoondata niet UIT staat). De telefoon moet Persoonlijke hotspot
  (iPhone) of Bluetooth-tethering (Android) aan hebben. Of NetworkManager de `bnep0`-interface daarna zelf
  oppakt, is **nog niet in de auto getest**.
* Telefoondata-budget: `bmw/net/data_budget.py` telt bytes uit `/sys/class/net/<iface>/statistics`, per maand,
  en sluit de telefoon boven `monthly_cap_mb`. SETTINGS → TELEFOONDATA zet het op UIT / ALLEEN ZOEKEN.
* Firewall op OS-niveau: `scripts/net/` (zie de README daar). Zonder die installatie meldt de app in het log dat
  de firewall niet gezet kon worden; de rest werkt.
* Albumhoezen: alleen uit cache of over een niet-metered, niet-telefoon verbinding.
* NET-bolletje in de topbalk; in `--demo` wisselt SETTINGS → NET WISSELEN (DEMO) tussen offline, telefoon en thuis.

## Testkaart

`python tests/tools/make_test_pmtiles.py <map>/nl.pmtiles` maakt een nep-kaartje rond de demo-rit (vereist
`pip install pmtiles mapbox-vector-tile`), handig om de kaartpagina te testen zonder echte data.

## Raspberry Pi

`pip install PyQt6-WebEngine` of, als er geen arm64-wheel is: `sudo apt install python3-pyqt6.qtwebengine`.
Prestaties van MapLibre/WebGL in QtWebEngine op een Pi 4 zijn **nog niet gemeten**.
