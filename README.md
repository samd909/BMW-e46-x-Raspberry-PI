# BMW E46 × Raspberry Pi dashboard

PyQt6-dashboard (1024×600) voor een BMW E46 met N46B20A / Bosch MEV9:
live motordata via OBD/K-line en auto-bediening via de K-Bus.
Roadmap: zie `PLAN_MEDIA_NAVIGATIE.md`.

## Starten

```bash
pip install -r requirements.txt
python main.py --demo          # nepdata, geen hardware nodig
python main.py                 # echte poorten uit config.toml
python main.py --port COM3 --obd-port COM4   # bv. op Windows
```

- Op een scherm van 1024×600 of kleiner start de app fullscreen, anders in een venster.
- Zonder hardware crasht niets: motordata toont `--` en de fout verschijnt in SETTINGS → LOG.
- **Live K-Bus TX staat standaard uit.** Zonder dat vinkje worden commando's alleen als `DEMO`-frame gelogd.

## Indeling

```
main.py              korte starter
config.toml          poorten, baud, schermgrootte, demo
bmw/app.py           entrypoint
bmw/config.py        config laden (toml + command-line)
bmw/ui/              thema, widgets, hoofdvenster
bmw/bus/kbus.py      K-Bus (framing, verzenden)
bmw/obd/mev9.py      MEV9 reader; mock.py = nepdata
bmw/nav/, bmw/net/     kaart/GPS, netwerkstatus + telefoondata-budget (zie docs/navigatie.md)
bmw/media/           Bluetooth via BlueZ (bluez.py), demo (mock.py), albumhoes (cover.py)
scripts/             init_cables.sh (udev: /dev/bmw-ibus, /dev/bmw-obd)
```

## Raspberry Pi

`sudo bash scripts/init_cables.sh` maakt de vaste poortnamen. De serienummers in dat script
zijn waarschijnlijk placeholders: zoek de echte met `udevadm info -a -n /dev/ttyUSB0`.

## DEMO-knop

Rechtsboven in de topbalk staat een **DEMO**-knop. Aan = nepdata (RPM, gas, snelheid, enz.) zodat je
het hele dashboard kunt bekijken zonder auto. Uit = weer de echte OBD-poort.

## Statusindicatoren

Naast de klok staan twee bolletjes: **K-BUS** en **OBD**. Helder = verbonden, gedimd = offline.
Zakt de USB-kabel eruit, dan probeert de app elke 2 seconden opnieuw te verbinden.

## Veiligheid

- Zonder het vinkje "LIVE K-BUS TX" gaat er niets de bus op.
- Met live TX aan worden raam-dicht, sloten en wissers geblokkeerd als de OBD-snelheid > 0 is of onbekend.

## Tests

```bash
python -m unittest discover -s tests -t .
```

## MEDIA (Bluetooth)

- Tab MEDIA: nu spelend (hoes, titel, voortgang, vorige/pauze/volgende, volume) en rechts de telefoons.
- **NIEUWE TELEFOON**: 3 minuten zichtbaar als "BMW E46" (naam instelbaar in `config.toml`); koppel vanaf je telefoon, de Pi bevestigt automatisch en vertrouwt hem.
- **ZOEK IN DE BUURT**: toont apparaten in de buurt; tik KOPPEL om vanaf de Pi te koppelen.
- **VERBIND / VERBREEK** wisselt tussen gekoppelde telefoons; **WIS** (2x tikken) vergeet een telefoon.
- Na opstarten probeert de Pi de laatst gebruikte telefoon te verbinden (`auto_connect`).
- Albumhoes: BlueZ levert die niet, dus wordt hij opgezocht op iTunes (alleen artiest + titel, gecachet in `~/.cache/bmw-e46`). Zet `cover_art_online = false` om dat uit te zetten.
- Raspberry Pi OS: heeft `bluez` en PipeWire nodig (standaard in Bookworm) voor de audio zelf; `sudo apt install bluez bluez-tools pipewire-audio libspa-0.2-bluetooth`.
