# OPDRACHT VOOR DE VOLGENDE AI — BMW E46 Media + Navigatie systeem (Raspberry Pi)

Je bent een ervaren embedded-Linux / Python / automotive ontwikkelaar. Je gaat mijn bestaande
Raspberry Pi project voor mijn BMW E46 (N46B20A motor, Bosch MEV9 DME) uitbreiden tot een
**werkend media- en navigatiesysteem**. Lees dit hele document eerst, stel daarna de vragen uit
sectie 9, en werk dan fase voor fase. Lever per fase werkende, geteste code en vertel me wat
ik in de auto moet testen voordat je naar de volgende fase gaat.

---

## 1. Het doel (in mijn woorden)

- Ik stap in, de Pi start op, mijn telefoon verbindt automatisch (draadloos).
- Ik open **Google Maps of Apple Maps** (of Waze) op mijn telefoon → de route/kaart staat groot
  op het scherm in de auto, met gesproken instructies door de speakers van de auto.
- Muziek (Spotify / Apple Music) van mijn telefoon speelt door de autospeakers, met titel/artiest
  op het scherm, en ik kan volgende/vorige/pauze doen met de **stuurknoppen (MFL)**.
- Mijn eigen dashboard (live motordata + auto-bediening via K-Bus) blijft bestaan en ik kan er
  met één tik/knop tussen wisselen.

## 2. Belangrijk technisch inzicht (niet over discussiëren, wel verifiëren)

Een telefoon stuurt zijn navigatie-scherm **niet** via gewone Bluetooth naar een ander apparaat.
Bluetooth (A2DP/AVRCP) doet alleen audio + metadata + knoppen. Kaartbeeld van Google/Apple Maps
op een autoscherm kan alleen via **Apple CarPlay** of **Android Auto**.

Gekozen aanpak:
- **Carlinkit CPC200-CCPA** USB-dongle (doet de Apple MFi-authenticatie, draadloze CarPlay én
  Android Auto via dongle).
- **LIVI** (https://github.com/f-io/LIVI, MIT, opvolger van pi-carplay / react-carplay) als
  CarPlay/Android Auto head-unit software op de Pi. LIVI ondersteunt CarPlay en Android Auto
  (wired + wireless) via Carlinkit CCPA/CCPW, en daarnaast native draadloze Android Auto op Linux,
  met hardware-video-decoding via GStreamer.
  - Controleer zelf de actuele README: vereiste OS-versie (Raspberry Pi OS Trixie / WebGL2),
    install-script, udev-regel voor de dongle (USB vendor 1314), en de firmware-beperkingen van
    de dongle.
  - Let op: LIVI doet geen Android Auto first-time provisioning; de telefoon moet eenmalig aan de
    dongle gekoppeld worden (zie LIVI README).
- **Mijn bestaande PyQt6 dashboard** blijft de "thuisbasis" (HOME/AUTO/SETTINGS). De huidige
  "OPEN GOOGLE MAPS" knop (Chromium kiosk naar google.com/maps) gaat eruit: de Pi heeft geen
  GPS, geen login, en je komt niet meer terug naar het dashboard.

Alternatieven die je mag noemen maar NIET als hoofdroute moet bouwen: OpenAuto/openDsh (alleen
Android), pycarplay (verouderd, te zwaar in pure Python), zelf CarPlay-protocol embedden in PyQt.

## 3. Huidige code (staat in deze map)

| Bestand | Wat het doet |
|---|---|
| `main.py` | PyQt6 app 1024x600, tabs HOME/AUTO/MEDIA/NAVI/SETTINGS, E46 oranje-rood thema |
| `kbus_backend.py` | `KBusManager`: seriële K-Bus (9600 8E1), TX van commando's (ramen, sloten, licht, MFL), ruwe RX naar log-queue. DEMO-modus tenzij "LIVE TX" aan staat |
| `mev9_reader.py` | `MEV9Reader` (QThread): leest OBD Mode 01 PIDs via BMW KWP-frames (B8 12 F1 …) op K-line |
| `engine_tab.py` | Oude, losse versie van het motor-scherm (ander thema). Wordt niet gebruikt |
| `init_cables.sh` | udev-regels → `/dev/bmw-ibus` (CP2102) en `/dev/bmw-obd` (FT232) |

## 4. Code review — dit eerst oplossen (Fase 0/1)

**Bugs / dood hout**
1. `engine_tab.py` gebruikt `from .mev9_reader import …` (relatieve import, crasht want dit is
   geen package), hardcoded `/dev/ttyUSB0`, en een ander kleurthema. → Verwijderen; de extra
   waarden die daar wel staan (korte/lange fuel trim, snelheid) in `main.py` HOME of AUTO opnemen.
   Voltage wordt ook al uitgelezen maar nergens getoond.
2. `main.py` stopt de `MEV9Reader` nooit (geen `closeEvent`) → thread en seriële poort blijven
   hangen. `error_received` wordt niet gekoppeld, dus de gebruiker ziet nooit dat OBD offline is.
3. De OBD-poort in SETTINGS wijzigen doet niets (reader wordt niet herstart).
4. `KBusManager`: de reader-thread doet geen framing; hij gooit ruwe byte-blokken in de log.
   Daardoor kan de app niet *reageren* op berichten (nodig voor stuurknoppen en CD-changer
   emulatie). `close()` gebruikt de lock niet → race met reader-thread; `running` wordt nooit
   False; geen automatische reconnect als USB even wegvalt.
5. `send()`: alleen een simpele 25 ms wachttijd; geen echo-controle/botsingsdetectie op de bus.
6. `MEV9Reader.read_all()` doet 11 requests achter elkaar met 0,35 s timeout → als de DME niet
   antwoordt duurt één ronde ~4 s. Geen reconnect bij USB-uitval. Het protocol (9600 8E1,
   Mode 01 PIDs in BMW KWP-header, echo van de adapter) moet **in de auto geverifieerd** worden;
   ga er niet blind van uit dat het klopt. Maak snelle PIDs (rpm, gas) vaker en temperaturen
   minder vaak; markeer data als "stale" na timeout.
7. Veiligheid: ramen/sloten/ruitenwissers kunnen tijdens het rijden bediend worden. → Blokkeer
   `pinch/lock/motion` commando's als OBD-snelheid > 0 km/h of onbekend. De `QMessageBox.exec()`
   blokkeert de UI; gebruik een niet-blokkerende bevestiging.
8. MEDIA-tab is een dummy (play-knop en volume doen niets). NAVI-tab opent Chromium (zie §2).
9. `init_cables.sh`: serials `0001` en `A6000001` lijken placeholders → laat mij met
   `udevadm info -a -n /dev/ttyUSB0` de echte waarden opzoeken.
10. Projecthygiëne: geen `requirements.txt`, geen README, geen `.gitignore` (`__pycache__` staat in de map),
    geen logbestand, geen autostart. De Pi heeft geen RTC → klok kan fout staan zonder netwerk.

**Gewenste structuur na refactor** (voorstel, mag je verbeteren):
```
bmw/
  app.py              # entrypoint, start alle services
  ui/                 # PyQt pagina's (home, auto, media, settings), thema in één plek
  bus/kbus.py         # framing parser + TX queue + reconnect
  bus/kbus_messages.py# decoders (MFL knoppen, CDC, enz.)
  obd/mev9.py         # reader met reconnect en poll-prioriteit
  media/              # bluetooth/AVRCP + LIVI-integratie
  system/             # app-switcher, power/shutdown
config.toml           # poorten, baud, opties
scripts/              # install.sh, udev, systemd units
requirements.txt, README.md
```

## 5. Architectuur van het eindsysteem

```
 iPhone / Android ──(WiFi+BT)──> Carlinkit CCPA ──USB──> Raspberry Pi
                                                          ├─ LIVI (CarPlay/AA, fullscreen)
                                                          ├─ PyQt dashboard (HOME/AUTO/SETTINGS)
                                                          ├─ app-switcher (één zichtbaar tegelijk)
 Stuurknoppen (MFL) ──K-Bus──> /dev/bmw-ibus ─────────────┤  → media-acties / scherm wisselen
 DME MEV9 ──K-line──> /dev/bmw-obd ───────────────────────┘  → motordata
 Pi audio-uit (USB DAC) ──> auto-radio (AUX of CD-changer ingang) ──> speakers
 USB-microfoon ──> Pi (bellen / Siri / Google Assistant via CarPlay/AA)
```

**Schermwisselen**: één tegelijk op 1024x600. Kies en onderbouw één van:
- (a) LIVI altijd draaiend op de achtergrond, PyQt-dashboard ervoor/erachter zetten via de
  window manager (Wayland/labwc of X11 + wmctrl/xdotool), met een klein altijd-zichtbaar
  "BMW"-knopje om terug te gaan;
- (b) wisselen via een stuurknop (bv. lang drukken op R/T of telefoon-knop) uitgelezen via K-Bus.
Doe bij voorkeur beide. Bij inkomend gesprek of als de telefoon verbindt mag automatisch naar
LIVI gewisseld worden (instelbaar).

**Audio naar de speakers** (hangt af van mijn radio, zie vragen):
- Als de radio een AUX-ingang heeft: Pi → (ground-loop isolator) → AUX.
- Anders: **CD-changer emulatie via K-Bus**: de Pi doet zich voor als CD-wisselaar (adres 0x18),
  antwoordt op de polls van de radio, zodat de radio naar "CD" schakelt; het analoge Pi-signaal
  gaat naar de CDC-audio-ingang achter de radio/in de kofferbak. Onderzoek de exacte berichten
  (announce, poll/pong, CD-status-antwoorden) uit bekende I/K-Bus documentatie en verifieer met
  sniffen op mijn auto. Bijkomend voordeel: de radio-knoppen next/prev worden dan CD-commando's
  die je naar media-acties kunt vertalen.

**Stuurknoppen (MFL)**: bouw een K-Bus framer (sync op lengte + XOR-checksum), decodeer
MFL-berichten (bron 0x50 → radio 0x68/telefoon 0xC8, o.a. 0x3B knop-events en 0x32 volume) en
map: next/prev/pause/scherm-wissel/spraakassistent. Vertrouw de bytewaarden niet uit je hoofd:
maak een "sniff mode" in SETTINGS die gedecodeerde berichten toont zodat ik elke knop kan drukken
en we de mapping samen vastleggen. (Let op: de huidige `R/T (MFL)` payload `50 04 68 3B 02` is
waarschijnlijk niet de echte R/T-code.) Media-acties naar LIVI/de telefoon sturen via wat LIVI
daarvoor biedt (controleer: toetsenbord-shortcuts, API/IPC); anders via BlueZ AVRCP (D-Bus
`org.bluez.MediaPlayer1`).

**MEDIA-tab in mijn dashboard**: toon titel/artiest/album/positie + knoppen. Bron: wat LIVI
beschikbaar stelt, of BlueZ AVRCP metadata. Optioneel (Fase 6): pure Bluetooth-muziek zonder
CarPlay — Pi als A2DP-sink (BlueZ + PipeWire of bluez-alsa), automatische pairing/reconnect met
mijn telefoon. Let op conflicten: als de telefoon via de dongle verbonden is moet de Pi niet ook
als A2DP-sink claimen.

## 6. Hardware (laat mij weten wat ik nog moet kopen)

- Raspberry Pi 4 (4 GB+) of liever Pi 5, met koeling
- Carlinkit **CPC200-CCPA** (draadloos; CCPW is alleen bedraad)
- Touchscreen 1024x600 (al aanwezig)
- USB-DAC (betere audio dan de Pi-jack) + ground-loop isolator
- USB-microfoon (voor bellen/Siri), ergens bij de binnenspiegel/stuurkolom
- Goede 12V→5V voeding (Pi 5: 5V/5A) met **contactsignaal + nette shutdown** (bv. een
  ignition-sense power HAT/relais) om SD-kaart corruptie te voorkomen
- Optioneel: RTC-module (klok), USB-SSD i.p.v. SD-kaart

## 7. Fases met acceptatiecriteria

**Fase 0 — Opruimen**: `.gitignore`, `requirements.txt`, README, structuur uit §4,
`engine_tab.py` weg, config-bestand. ✅ App start op mijn laptop zonder hardware (alles in
DEMO/mock-modus, geen crash als poorten ontbreken).

**Fase 1 — Robuuste backends**: K-Bus framer + decoder + TX-queue + reconnect; MEV9 reader met
reconnect, prioriteiten, stale-detectie, nette stop; snelheidsblokkade voor gevaarlijke commando's;
status-indicatoren (K-BUS / OBD online/offline) in de header. Schrijf unit tests voor framing,
checksum en decoders met opgenomen voorbeeld-bytes. ✅ Tests groen; USB eruit/erin trekken
herstelt vanzelf binnen 5 s.

**Fase 2 — CarPlay/Android Auto**: LIVI installeren op de Pi (script in `scripts/`), dongle
udev-regel, autostart. ✅ iPhone én Android verbinden draadloos binnen ~30 s na opstart; Google
Maps / Apple Maps zichtbaar fullscreen op 1024x600; touch werkt.

**Fase 3 — Integratie/schermwissel**: app-switcher (§5), NAVI-tab in het dashboard wordt
"OPEN CARPLAY / ANDROID AUTO", terugknop naar dashboard. ✅ Wisselen < 1 s, geen zwarte schermen,
LIVI-verbinding blijft staan tijdens wisselen.

**Fase 4 — Audio in de auto**: route afhankelijk van mijn radio (AUX of CDC-emulatie).
Navigatie-instructies en muziek hoorbaar, geen brom. ✅ Radio schakelt automatisch naar de Pi-bron
bij opstart (bij CDC-emulatie).

**Fase 5 — Stuurknoppen**: sniff-mode + mapping in config + acties. ✅ Next/prev/pauze en
schermwissel werken vanaf het stuur.

**Fase 6 — MEDIA-tab + (optioneel) Bluetooth A2DP**: nu-speelt info, knoppen, volume.

**Fase 7 — Productie**: systemd services (dashboard, LIVI, watchdog), automatische start in
kiosk/fullscreen, nette shutdown op contactsignaal, read-only/overlay filesystem overwegen,
logrotate. ✅ 20x contact aan/uit zonder corruptie of handmatige ingreep.

## 8. Werkregels voor jou (de AI)

- Niets verzinnen over BMW bus-codes: markeer onzekere bytewaarden als `# TODO verifiëren` en
  laat ze mij in de auto testen via sniff-mode.
- **Live K-Bus TX blijft standaard UIT** (zoals nu). Nooit automatisch ramen/sloten/wissers
  aansturen. CDC-emulatie mag alleen de berichten sturen die daarvoor nodig zijn.
- Houd het thema van `main.py` aan (zwart, #FF4A1C) en schermformaat 1024x600, grote touch-targets.
- Kleine stappen, elke fase los testbaar, en geef bij elke fase: wat veranderd is, hoe te
  installeren, en een korte testlijst voor in de auto.
- Geen wijzigingen aan de dongle-firmware tenzij ik het expliciet vraag.

## 9. Vraag mij dit EERST

1. Welke telefoon(s): iPhone, Android of allebei?
2. Welke radio zit er in de auto (Business CD, Business radio + CD-wisselaar, Navi/MK4, aftermarket)?
   Heeft hij een AUX-ingang? Zit er een (oude) CD-wisselaar in de kofferbak?
3. Welke Pi (4 of 5, hoeveel RAM) en welk OS staat erop (Bookworm/Trixie, X11 of Wayland)?
4. Heb ik de Carlinkit dongle al, en welk model?
5. Waar zit mijn I/K-Bus adapter op aangesloten (achter de radio, bij het stuur, ander punt)?
6. Wil ik dat de Pi automatisch naar CarPlay wisselt zodra de telefoon verbindt, of op HOME blijft?
