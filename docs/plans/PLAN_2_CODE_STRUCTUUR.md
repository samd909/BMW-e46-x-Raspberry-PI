# PLAN 2 — Schone, toegankelijke code-structuur — prompt voor de volgende AI

Je bent een ervaren Python/PyQt6 ontwikkelaar die goed is in opruimen en uitleggen. Maak mijn
BMW E46 Raspberry Pi project **netjes, voorspelbaar en makkelijk aan te passen — ook voor mij
zelf** (ik ben geen professionele programmeur). Verander **geen gedrag** tenzij hieronder
gevraagd; dit is een refactor. Doe dit vóór nieuwe features (navigatie, CarPlay).

---

## 1. Huidige stand (al gedaan, nog niet gecommit)

- `bmw/` package: `app.py`, `config.py`, `ui/{main_window,theme,widgets}.py`,
  `bus/kbus.py`, `obd/{mev9,mock}.py`; `config.toml`, `--demo` modus, README, `.gitignore`,
  `scripts/init_cables.sh`. `engine_tab.py` is verwijderd.

**Wat nog rommelig is**
1. `bmw/ui/main_window.py` (357 regels) bevat alle 5 tabs + logica (K-Bus versturen, Maps
   starten, klok, log) door elkaar. Een tab aanpassen = door één groot bestand zoeken.
2. De K-Bus commando's (ramen, sloten, licht) staan als Python-dict in `bus/kbus.py`. Een knop
   toevoegen vereist code aanpassen.
3. Welke motorwaarden op HOME staan is hardcoded in `main_window.py`.
4. Geen tests, geen linter/formatter, geen type hints, geen `pyproject.toml`.
5. Gemengde regeleinden (CRLF en LF) → rommelige git-diffs. Geen `.gitattributes`.
6. Geen echte logging (alleen tekst in de LOG-widget), geen logbestand.
7. K-Bus heeft geen mock zoals OBD wel heeft.
8. Plannen staan los in de hoofdmap.

## 2. Doelstructuur

```
BMW e46 x Raspberry PI/
├── README.md                 # wat is dit, snel starten (laptop + Pi), waar staat wat
├── pyproject.toml            # dependencies, ruff, pytest-config, entrypoint `bmw`
├── config.toml               # MIJN instellingen (poorten, scherm, veiligheid, nav)
├── .gitattributes            # * text=auto eol=lf
├── main.py                   # blijft: python main.py [--demo]
│
├── bmw/
│   ├── app.py                # start: config → services → venster
│   ├── config.py             # dataclasses per sectie + validatie met duidelijke foutmeldingen
│   ├── log.py                # logging-setup: console + bestand + LOG-tab
│   ├── core/
│   │   ├── services.py       # Services-container: kbus, obd, (later) media, nav
│   │   └── signals.py        # gedeelde app-signals (bv. speed_changed, connection_status)
│   ├── bus/                  # K-Bus: hardware-laag
│   │   ├── kbus.py           # verbinding, framing, TX-queue, reconnect
│   │   ├── messages.py       # decoders (MFL e.d.)
│   │   └── mock.py           # nep-K-Bus voor --demo
│   ├── obd/
│   │   ├── mev9.py
│   │   └── mock.py
│   ├── ui/
│   │   ├── main_window.py    # ALLEEN: header, tab-balk, pagina's registreren (< 100 regels)
│   │   ├── theme.py          # alle kleuren/fonts/maten op één plek
│   │   ├── widgets.py        # Metric, lijnen, koppen, (later) toetsenbord
│   │   └── pages/            # één bestand per tab
│   │       ├── __init__.py   # PAGES-lijst: volgorde + naam van de tabs
│   │       ├── home_page.py
│   │       ├── auto_page.py
│   │       ├── media_page.py
│   │       ├── navi_page.py
│   │       └── settings_page.py
│   └── (later) media/, nav/  # zie PLAN_1 en PLAN_MEDIA_NAVIGATIE
│
├── data/                     # instelbare inhoud, GEEN code
│   ├── kbus_commands.toml    # alle knoppen op de AUTO-tab
│   └── home_metrics.toml     # welke motorwaarden waar op HOME staan
│
├── tests/                    # pytest: kbus framing/checksum, config, decoders, mocks
├── scripts/                  # init_cables.sh, install_pi.sh, systemd/*.service
└── docs/
    ├── plans/                # alle PLAN_*.md (ook PLAN_MEDIA_NAVIGATIE.md hierheen)
    ├── aanpassen.md          # "HOE DOE IK…" handleiding voor mij (zie §4)
    └── architectuur.md       # 1 plaatje + korte uitleg van de lagen
```

**Regels voor de lagen** (in `docs/architectuur.md` uitleggen):
- `bus/` en `obd/` weten niets van de UI; ze geven data via Qt-signals.
- `ui/pages/*` lezen data uit `services` en tonen het; geen seriële code in de UI.
- Elke hardware-service heeft een `mock.py`; `--demo` gebruikt alle mocks.
- Instellingen in `config.toml`, inhoud (knoppen, metrics) in `data/*.toml`, nooit hardcoded.
- Eén pagina = één klasse met dezelfde vorm:
  ```python
  class HomePage(QWidget):
      TITLE = "HOME"
      def __init__(self, services, parent=None): ...
  ```
  Een tab toevoegen = bestand maken + één regel in `pages/__init__.py`.

## 3. Voorbeeld data-bestanden

```toml
# data/kbus_commands.toml — knoppen op de AUTO-tab
# risk: normal | pinch | lock | motion  (alles behalve normal vraagt bevestiging
#        en is geblokkeerd tijdens het rijden)
[[group]]
name = "Ramen"
  [[group.command]]
  label = "Linksvoor OPEN"
  frame = "3F 05 00 0C 52 01"
  risk = "normal"
  repeat = 2
  verified = false      # true zodra ik het in de auto getest heb (nu nog '*' in de labels)
```

```toml
# data/home_metrics.toml
[[hero]]  # grote waarden bovenaan
key = "rpm"
title = "ENGINE SPEED"
unit = "RPM"
max = 6800

[[row]]   # kleine waarden, rij per rij
items = ["intake", "maf", "timing", "load"]
```
Valideer bij het laden (onbekende key, fout frame, lengte/checksum) met een duidelijke melding
die zegt welk bestand en welke regel.

## 4. `docs/aanpassen.md` — handleiding voor mij

Korte recepten met exact welk bestand en een voorbeeld:
- Een K-Bus knop toevoegen/verwijderen of als "getest" markeren
- Een motorwaarde op HOME verplaatsen of toevoegen (en een nieuwe PID uitlezen in `mev9.py`)
- Kleur/lettergrootte aanpassen (`theme.py`)
- Een nieuwe tab maken
- Poorten wijzigen, demo-modus aan/uit, live TX aan/uit
- Logbestand vinden, tests draaien (`pytest`), code netjes maken (`ruff format`, `ruff check`)
- Updaten op de Pi (`git pull` + service herstarten)

## 5. Werkwijze & acceptatie

Stappen (elke stap een aparte git-commit met duidelijke Nederlandse boodschap):
1. Commit eerst de huidige (ongecommitte) stand zoals hij is.
2. `.gitattributes` + alle bestanden naar LF; `pyproject.toml`; ruff + pytest instellen.
3. `main_window.py` opsplitsen in `pages/`; gedrag identiek.
4. `services`-container + `log.py`; LOG-tab leest uit logging-handler.
5. K-Bus commando's en HOME-metrics naar `data/*.toml` + validatie + tests.
6. K-Bus mock; `--demo` draait alles zonder hardware.
7. Plannen naar `docs/plans/` (README-links bijwerken), `docs/aanpassen.md`, `docs/architectuur.md`.
8. Type hints op publieke functies; docstrings kort en in het Nederlands.

✅ Klaar als:
- `python main.py --demo` werkt op Windows en op de Pi, alle tabs zien er hetzelfde uit als nu.
- `pytest` groen, `ruff check` schoon.
- Geen bestand in `bmw/` langer dan ~250 regels.
- Ik kan met alleen `docs/aanpassen.md` een knop toevoegen zonder Python aan te raken.
- Live K-Bus TX staat nog steeds standaard UIT.

## 6. Niet doen

- Geen nieuwe features of frameworks (geen QML-omzetting, geen andere GUI-library).
- Geen gedragswijziging van K-Bus/OBD-protocol; alleen verplaatsen en testbaar maken.
- Geen bestanden verwijderen die je niet begrijpt: vraag het.
