"""Unit normalisation for kinetic parameters and assay conditions.

Targets (see README, section 8):

* kcat -> s^-1
* Km   -> M
* temperature -> degrees Celsius

Functions here are pure and never guess. An unrecognised unit returns a
result with ``value=None`` and a machine-readable ``reason`` so that the QC
step can record *why* a measurement was excluded instead of silently
dropping it.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

# Multipliers into the canonical unit.
_KCAT_TO_PER_SECOND = {"s^-1": 1.0, "min^-1": 1.0 / 60.0, "h^-1": 1.0 / 3600.0}
_CONC_TO_MOLAR = {"m": 1.0, "mm": 1e-3, "um": 1e-6, "nm": 1e-9, "pm": 1e-12}

CANONICAL_UNIT = {"kcat": "s^-1", "km": "M"}


@dataclass(frozen=True)
class Normalised:
    value: float | None
    unit: str | None
    reason: str | None = None  # set when value is None

    @property
    def ok(self) -> bool:
        return self.value is not None


def parse_number(raw: object) -> float | None:
    """Parse a number from text; return None for blanks or junk (never 0)."""
    if raw is None:
        return None
    if isinstance(raw, int | float):
        return None if math.isnan(raw) else float(raw)
    text = str(raw).strip().replace(",", ".")
    if not text or text.lower() in {"na", "nan", "-", "n/a"}:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    return None if math.isnan(value) else value


def _canonical_rate_unit(unit: str) -> str | None:
    """Map spellings like 's^(-1)', '1/s', 'min-1', 'per second' to a key."""
    u = unit.strip().lower().replace(" ", "")
    u = u.replace("(", "").replace(")", "").replace("−", "-")
    aliases = {
        "s^-1": "s^-1", "s-1": "s^-1", "1/s": "s^-1", "/s": "s^-1", "sec^-1": "s^-1",
        "min^-1": "min^-1", "min-1": "min^-1", "1/min": "min^-1", "/min": "min^-1",
        "h^-1": "h^-1", "h-1": "h^-1", "1/h": "h^-1", "hr^-1": "h^-1", "/h": "h^-1",
    }  # fmt: skip
    return aliases.get(u)


def _canonical_conc_unit(unit: str) -> str | None:
    u = unit.strip().replace(" ", "")
    # Both the micro sign (U+00B5) and Greek mu (U+03BC) occur in the wild.
    u = u.replace("µ", "u").replace("μ", "u").lower()
    u = re.sub(r"mol/l$|mol/dm3$|mol\*l\^-1$", "m", u)  # mmol/l -> mm, mol/l -> m
    u = u.replace("mmolar", "mm").replace("umolar", "um").replace("molar", "m")
    return u if u in _CONC_TO_MOLAR else None


def normalise_kcat(value: object, unit: object) -> Normalised:
    v = parse_number(value)
    if v is None:
        return Normalised(None, None, "missing_or_unparseable_value")
    if unit is None or not str(unit).strip():
        return Normalised(None, None, "missing_unit")
    key = _canonical_rate_unit(str(unit))
    if key is None:
        return Normalised(None, None, f"unsupported_kcat_unit:{unit}")
    return Normalised(v * _KCAT_TO_PER_SECOND[key], "s^-1")


def normalise_km(value: object, unit: object) -> Normalised:
    v = parse_number(value)
    if v is None:
        return Normalised(None, None, "missing_or_unparseable_value")
    if unit is None or not str(unit).strip():
        return Normalised(None, None, "missing_unit")
    key = _canonical_conc_unit(str(unit))
    if key is None:
        return Normalised(None, None, f"unsupported_km_unit:{unit}")
    return Normalised(v * _CONC_TO_MOLAR[key], "M")


def normalise_parameter(parameter_type: str, value: object, unit: object) -> Normalised:
    p = (parameter_type or "").strip().lower()
    if p == "kcat":
        return normalise_kcat(value, unit)
    if p == "km":
        return normalise_km(value, unit)
    return Normalised(None, None, f"parameter_type_out_of_scope:{parameter_type}")


def normalise_temperature(raw: object) -> Normalised:
    """Accept '25', '25 °C', '25C', '298.15 K'. Bare numbers are taken as °C
    (SABIO-RK reports temperature in °C)."""
    if raw is None:
        return Normalised(None, None, "missing_temperature")
    text = str(raw).strip()
    if not text or text.lower() in {"nan", "na", "-"}:
        return Normalised(None, None, "missing_temperature")
    m = re.fullmatch(r"([-+]?\d+(?:[.,]\d+)?)\s*(°\s*c|c|k|°k)?", text, flags=re.IGNORECASE)
    if not m:
        return Normalised(None, None, f"unparseable_temperature:{text}")
    value = float(m.group(1).replace(",", "."))
    unit = (m.group(2) or "c").replace("°", "").replace(" ", "").lower()
    if unit == "k":
        value -= 273.15
    return Normalised(round(value, 6), "degC")


def log10_or_none(value: float | None) -> float | None:
    """log10 for strictly positive values; None otherwise (no -inf, no NaN)."""
    if value is None or value <= 0:
        return None
    return math.log10(value)
