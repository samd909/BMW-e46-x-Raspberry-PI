"""Container met de gedeelde services; de pagina's krijgen dit i.p.v. los de hele hoofdvenster-klasse."""
from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class Services:
    cfg: Any
    kbus: Any
    bt: Any
    net: Any
    budget: Any
    speed_kmh: Optional[float] = None    # laatste OBD-snelheid (None = onbekend); door het hoofdvenster gezet
