"""Gedeelde datamodellen voor navigatie."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Position:
    lat: float
    lon: float
    speed_kmh: float = 0.0
    heading: float = 0.0     # graden, 0 = noord
    fix: bool = True
