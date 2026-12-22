"""Räte und ihre Eckdaten aus config/councils.yaml."""

from dataclasses import dataclass
from functools import cache

import yaml

from .paths import CONFIG


@dataclass(frozen=True)
class Council:
    code: str  # NR oder SR, so auch in Export und URL (klein geschrieben)
    key: str  # Stammdaten-Schlüssel, sprachunabhängig
    api: str  # nc oder cs, Teil der Endpunkte von ws.parl.ch
    seats: int
    first_complete_session: int
    first_legislature: int  # erste aufgenommene Legislatur (davor nichts publiziert)

    @property
    def slug(self) -> str:
        return self.code.lower()


@cache
def councils() -> dict[str, Council]:
    raw = yaml.safe_load((CONFIG / "councils.yaml").read_text(encoding="utf-8"))
    return {code: Council(code=code, **values) for code, values in raw.items()}


def council(code: str) -> Council:
    try:
        return councils()[code.upper()]
    except KeyError:
        raise ValueError(f"Unbekannter Rat: {code} (erlaubt: {', '.join(councils())})") from None


def council_code(value: dict | None) -> str | None:
    """Rat aus einem Stammdaten-Objekt der Schnittstelle, über den sprachunabhängigen Schlüssel.

    Die Abkürzung taugt nicht: Sie heisst auf Französisch CN und CE.
    """
    if not value:
        return None
    by_key = {c.key: c.code for c in councils().values()}
    return by_key.get(str(value.get("key")))
