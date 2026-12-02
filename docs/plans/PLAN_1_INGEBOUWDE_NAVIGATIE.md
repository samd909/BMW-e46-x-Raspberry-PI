# PLAN 1 — Ingebouwde navigatie (offline, op de Pi zelf) — prompt voor de volgende AI

Je bent een ervaren Python/Qt + GIS ontwikkelaar. Bouw een **eigen navigatiesysteem** in mijn
bestaande PyQt6-dashboard voor mijn BMW E46 (Raspberry Pi, scherm 1024x600 touch). Het moet
**"chill" werken**: snel opstarten, vloeiende kaart, duidelijke instructies, Nederlandse stem,
en ook werken **zonder internet**. Dit staat los van CarPlay/Android Auto
(`PLAN_MEDIA_NAVIGATIE.md`): de ingebouwde navigatie is het eigen systeem / de offline-backup.

> Voer eerst `PLAN_2_CODE_STRUCTUUR.md` uit (of check dat het gedaan is). Navigatie komt in
> `bmw/nav/` en `bmw/ui/pages/navi_page.py` volgens die structuur.

---

## 1. Wat "chill" betekent (acceptatie-eisen)

- Kaart zichtbaar binnen 3 s na openen van de NAVI-tab; pannen/zoomen vloeiend (doel 30 fps op Pi 5).
- Bestemming kiezen in ≤ 3 tikken via **Thuis / Werk / Favorieten / Recent**, of zoeken met
  autocomplete op adres/plaats/postcode.
- Route berekend binnen ~2 s (Nederland). Automatisch herberekenen als ik afwijk.
- Grote volgende-afslag-kaart (pijl + afstand + straatnaam), ETA, resterende km, huidige snelheid,
  **maximumsnelheid** (uit OSM), rijstrook-info als beschikbaar.
- Gesproken instructies in het Nederlands, **offline**. Muziek wordt zachter tijdens een instructie.
- Kaart draait mee met de rijrichting (heading-up), zoomt automatisch uit op de snelweg en in bij
  afslagen. Automatisch donker kaartthema 's avonds, in het E46-oranje/zwart thema.
- Rijveiligheid: typen/zoeken uitgeschakeld boven ~5 km/h (snelheid uit GPS en OBD); favorieten
  en "stop navigatie" blijven werken. Stuurknop (MFL) kan de laatste instructie herhalen.
- Alles werkt zonder internet. Met internet (telefoon-hotspot) mag zoeken beter worden.

## 2. Gekozen techniek (verifieer actuele versies zelf)

| Onderdeel | Keuze | Waarom / opmerkingen |
|---|---|---|
| GPS | USB GNSS-ontvanger (u-blox 7/8/M8, bv. VK-162) + **gpsd** | Pi heeft geen GPS. gpsd geeft positie/snelheid/koers; Python-client met reconnect |
| Kaartdata | **OpenStreetMap vector tiles** als één **PMTiles**-bestand (Protomaps basemap, extract Benelux of NL + grensgebied) | Eén bestand op SSD/SD, geen tile-server nodig |
| Kaartweergave | **MapLibre GL JS** in `QWebEngineView`, lokaal geladen, praat met Python via `QWebChannel` | Werkt met PyQt6; GPU (WebGL) op Pi 4/5. Installeer PyQt6-WebEngine via apt op de Pi (`python3-pyqt6.qtwebengine`) — pip-wheels voor arm64 kunnen ontbreken, controleer |
| Alternatief kaart | MapLibre Native Qt + QtLocation-plugin (QML) | Alleen als WebEngine te traag is; vereist zelf bouwen en mogelijk PySide6 i.p.v. PyQt6. Noem het, bouw het niet standaard |
| Routering | **Valhalla** lokaal (eigen proces, HTTP op localhost) | Offline routes met afslag-instructies, ondersteunt Nederlandse instructieteksten, herberekenen. Tiles bouwen op mijn PC (sneller) en kopiëren naar de Pi |
| Adres zoeken offline | Eigen **SQLite FTS5**-index van adressen (BAG/PDOK open data of OSM-adressen) + plaatsnamen/POI's | Snelle autocomplete zonder internet |
| Adres zoeken online | **PDOK Locatieserver** (gratis NL geocoder) als er internet is | Fallback-volgorde: online → offline index |
| Stem | **Piper TTS** offline | Laat mij kiezen tussen nl_NL en nl_BE stemmen; sommige gebruikers vinden de nl_BE stemmen natuurlijker. Zinnen vooraf genereren en cachen |
| Snelheid in tunnels | GPS + OBD-snelheid (al aanwezig) voor simpele dead-reckoning | Positie langs de route doorschuiven als GPS wegvalt |

Geen online Google Maps API's of ander betaald/afgesloten spul. Licenties respecteren
(OSM-attributie onderin de kaart tonen).

## 3. Architectuur (binnen de structuur van Plan 2)

```
bmw/nav/
  gps.py          # GpsService (QObject): gpsd-client, signal position(lat, lon, speed, heading, fix)
  router.py       # RouterService: praat met Valhalla (localhost), route(), reroute()
  guidance.py     # GuidanceEngine: snapt positie op route (map-matching light), volgende
                  # manoeuvre, afstanden, ETA, off-route detectie → reroute
  geocoder.py     # Geocoder: online PDOK → offline SQLite FTS, één interface
  voice.py        # VoiceService: Piper → wav-cache → afspelen, ducking van media
  places.py       # Favorieten, Thuis/Werk, Recent (JSON/SQLite in ~/.local/share/bmw)
  models.py       # dataclasses: Position, Route, Maneuver, Place
bmw/ui/pages/navi_page.py      # NAVI-tab: kaart + overlay-kaarten + zoekscherm
bmw/ui/nav/
  map_view.py     # QWebEngineView + QWebChannel brug
  web/index.html, map.js, style-dark.json, style-day.json   # MapLibre, lokaal
  search_screen.py, keyboard.py (groot touch-toetsenbord)
scripts/nav/
  build_valhalla_tiles.sh  # op PC: OSM .pbf (Geofabrik) → valhalla_tiles.tar
  build_pmtiles.sh         # extract Benelux PMTiles
  build_address_index.py   # BAG/OSM → addresses.sqlite (FTS5)
  install_nav_pi.sh        # gpsd, valhalla, piper + stemmen, systemd-unit voor valhalla
data/ (NIET in git, pad in config.toml)
  maps/benelux.pmtiles, valhalla/valhalla_tiles.tar, addresses.sqlite, voices/
```

Regels: UI praat alleen met services via Qt-signals/slots; services kennen de UI niet.
Alles heeft een **mock** (MockGps die een opgenomen GPX-rit afspeelt, MockRouter) zodat ik de
hele navigatie op mijn laptop in `--demo` kan testen.

Config in `config.toml`:
```toml
[nav]
data_dir = "/home/pi/bmw-data"
gpsd_host = "127.0.0.1"
valhalla_url = "http://127.0.0.1:8002"
voice = "nl_BE-..."     # gekozen Piper-stem
online_geocoder = true
night_mode = "auto"     # auto | day | night
```

## 4. Fases met acceptatiecriteria

**N1 — Kaart op het scherm**: PMTiles + MapLibre in de NAVI-tab, donker E46-thema,
zoom/pan met touch, OSM-attributie. ✅ Vloeiend op de Pi, werkt zonder internet.

**N2 — GPS**: gpsd-service, eigen positie-pijl, volgmodus (heading-up/north-up knop),
"geen GPS-fix" indicator. MockGps speelt een GPX af. ✅ Pijl beweegt vloeiend (interpolatie
tussen 1 Hz-fixes), snelheid klopt met OBD.

**N3 — Zoeken & plaatsen**: zoekscherm met groot toetsenbord, autocomplete (< 150 ms per
toets offline), Thuis/Werk/Favorieten/Recent, lang-drukken op de kaart = "navigeer hierheen".
✅ Postcode + huisnummer vindt het juiste adres.

**N4 — Route**: Valhalla lokaal, route tekenen, overzicht (afstand, tijd, aankomst), 1–2
alternatieven, optie "vermijd snelweg/tol". ✅ Route Amsterdam→Eindhoven < 2 s op de Pi.

**N5 — Begeleiding**: GuidanceEngine met manoeuvre-kaart, afstand-aftellen, ETA, max-snelheid,
off-route detectie (bv. > 40 m van route gedurende > 4 s) → automatisch herberekenen.
Unit tests met opgenomen GPX-ritten (op route, afwijking, rotonde, tunnel). ✅ Tests groen.

**N6 — Stem**: Piper offline, instructies op vaste momenten (bv. 1 km / 300 m / nu op de
snelweg, 500 m / 100 m in de stad), cache, volumeknop, mute-knop, MFL-knop "herhaal".
✅ Geen haperingen in de UI tijdens het genereren (aparte thread/proces).

**N7 — Polish**: auto-zoom op snelheid, dag/nacht, "stuur bestemming naar auto": de Pi toont
een QR-code naar een klein lokaal webformulier (via telefoon-hotspot) om een adres of gedeelde
Google Maps-link te plakken. Hervat de laatste route na een herstart (contact uit/aan bij tanken).
✅ 30 min rijden zonder crash; geheugen stabiel.

**N8 — Data-updates**: één script op mijn PC dat kaart, routetiles en adresindex ververst en naar
de Pi kopieert (USB of rsync). Documenteer het in `docs/`.

## 5. Werkregels voor jou

- Bouw op de structuur van Plan 2; elke nieuwe module krijgt een mock en tests.
- Zware dingen (Valhalla, Piper, index-opbouw) nooit in de UI-thread.
- Schrijf in `docs/navigatie.md` hoe ik kaarten update, een stem wissel en favorieten aanpas.
- Geef per fase: wat er veranderd is, hoe ik het installeer, en een testlijst voor in de auto.
- Verzin geen bestandsnamen van stemmen of downloads: zoek de actuele op en noem de bron.

## 6. Vraag mij eerst

1. Pi 4 of Pi 5, hoeveel RAM, SD of SSD (hoeveel GB vrij)?
2. Welk gebied: alleen Nederland, Benelux, of ook Duitsland/Frankrijk (bepaalt de opslag)?
3. Heb ik al een USB GPS-ontvanger? Waar kan de antenne zitten (dashboard/achter de ruit)?
4. Heb ik vaak een telefoon-hotspot aan in de auto (voor online zoeken)?
5. Thuis- en werkadres om alvast als favoriet in te stellen (of laat ik dat zelf doen)?
