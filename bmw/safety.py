"""Veiligheidsregels voor commando's die de auto fysiek bewegen."""

DANGEROUS_RISKS = ('pinch', 'lock', 'motion')


def block_reason(risk, speed_kmh, live):
    """Geef een reden (tekst) als het commando geblokkeerd moet worden, anders None.

    Alleen relevant bij echte TX (live): in DEMO gaat er niets de bus op.
    Onbekende snelheid (OBD offline) telt als 'niet veilig'.
    """
    if not live or risk not in DANGEROUS_RISKS:
        return None
    if speed_kmh is None:
        return "Snelheid onbekend (OBD offline). Bediening geblokkeerd."
    if speed_kmh > 0:
        return f"De auto rijdt ({speed_kmh:.0f} km/h). Bediening geblokkeerd."
    return None
