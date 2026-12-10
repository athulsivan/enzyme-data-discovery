"""Rule-based quality control.

Each rule inspects one measurement and may emit a flag with a severity:

* ``reject``  - the measurement is excluded from the curated table and kept
  in ``rejected_measurements`` with the reason(s).
* ``warning`` - kept, but the flag is stored so analyses can filter on it.

Rules are deliberately small, named functions: the audit can then report
"how many records did rule X cost us?", which is one of the project's
research questions.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from enzyme_discovery.config import CurationSettings
from enzyme_discovery.curation.identifiers import MappingStatus
from enzyme_discovery.curation.units import (
    log10_or_none,
    normalise_parameter,
    normalise_temperature,
    parse_number,
)

REJECT = "reject"
WARNING = "warning"


@dataclass(frozen=True)
class Flag:
    measurement_id: str
    rule: str
    severity: str
    explanation: str


def _is_missing(x: object) -> bool:
    return x is None or x is pd.NA or (isinstance(x, float) and pd.isna(x)) or str(x).strip() == ""


def build_measurements(
    mapped: pd.DataFrame,
    settings: CurationSettings,
    parameter_types: tuple[str, ...] = ("kcat", "Km"),
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Normalise values and run QC rules.

    Returns ``(measurements, flags)``. ``measurements`` holds *every* input
    row (one per reported parameter) with normalised columns and a
    ``status`` of ``retained`` or ``rejected``; nothing is dropped.
    """
    in_scope = {p.lower() for p in parameter_types}
    rows: list[dict] = []
    flags: list[Flag] = []

    for rec in mapped.to_dict("records"):
        mid = f"sabio:{rec['sabio_entry_id']}:{rec['row_in_source']}"

        def flag(rule: str, severity: str, explanation: str, _mid: str = mid) -> None:
            flags.append(Flag(_mid, rule, severity, explanation))

        ptype = str(rec.get("parameter_type") or "")
        if ptype.lower() not in in_scope:
            flag("parameter_out_of_scope", REJECT, f"parameter type {ptype!r} not in pilot scope")

        # --- value + unit -------------------------------------------------
        norm = normalise_parameter(ptype, rec.get("start_value"), rec.get("unit"))
        if ptype.lower() in in_scope and not norm.ok:
            flag("unit_or_value_invalid", REJECT, norm.reason or "")
        if norm.ok and norm.value is not None and norm.value <= 0:
            flag("nonpositive_value", REJECT, f"normalised value {norm.value} <= 0")

        end = parse_number(rec.get("end_value"))
        start = parse_number(rec.get("start_value"))
        if end is not None and start is not None and end != start:
            flag("reported_as_range", REJECT, f"range {start}-{end}; no single value")

        # --- assay context -------------------------------------------------
        temp = normalise_temperature(rec.get("temperature_raw"))
        ph = parse_number(rec.get("ph"))
        if not temp.ok:
            sev = REJECT if settings.require_temperature else WARNING
            flag("missing_temperature", sev, temp.reason or "")
        if ph is None:
            flag("missing_ph", REJECT if settings.require_ph else WARNING, "pH not reported")
        elif not 0 <= ph <= 14:
            flag("ph_out_of_range", REJECT, f"pH {ph} outside 0-14")

        etype = rec.get("enzyme_type")
        if not _is_missing(etype) and "wildtype" not in str(etype).lower().replace(" ", ""):
            flag("not_wildtype", REJECT, f"enzyme type {etype!r}")

        if ptype.lower() == "km" and _is_missing(rec.get("associated_species")):
            flag("km_without_substrate", REJECT, "Km is meaningless without its substrate")

        # --- identifiers ----------------------------------------------------
        status = rec.get("mapping_status")
        if status != MappingStatus.MAPPED:
            flag("protein_not_mapped", REJECT, str(status))

        if _is_missing(rec.get("pubmed_id")):
            flag("missing_publication", WARNING, "no PubMed ID")

        rows.append(
            {
                "measurement_id": mid,
                "sabio_entry_id": rec["sabio_entry_id"],
                "accession": rec.get("accession"),
                "mapping_status": status,
                "organism": rec.get("organism"),
                "ec_number": rec.get("ec_number"),
                "parameter_type": ptype,
                "associated_species": rec.get("associated_species"),
                "original_value": rec.get("start_value"),
                "original_end_value": rec.get("end_value"),
                "original_unit": rec.get("unit"),
                "std_dev": rec.get("std_dev"),
                "normalized_value": norm.value,
                "normalized_unit": norm.unit,
                "log10_value": log10_or_none(norm.value),
                "ph": ph,
                "temperature_c": temp.value,
                "enzyme_type": etype,
                "substrates": rec.get("substrates"),
                "products": rec.get("products"),
                "pubmed_id": rec.get("pubmed_id"),
                "source_cache_key": rec.get("source_cache_key"),
            }
        )

    measurements = pd.DataFrame(rows)
    flags_df = pd.DataFrame([f.__dict__ for f in flags], columns=list(Flag.__dataclass_fields__))
    if measurements.empty:
        return measurements, flags_df

    dup_flags = _duplicate_flags(measurements)
    flags_df = pd.concat([flags_df, dup_flags], ignore_index=True)

    rejected_ids = set(flags_df.loc[flags_df["severity"] == REJECT, "measurement_id"])
    measurements["status"] = [
        "rejected" if m in rejected_ids else "retained" for m in measurements["measurement_id"]
    ]
    reasons = (
        flags_df[flags_df["severity"] == REJECT]
        .groupby("measurement_id")["rule"]
        .agg(lambda r: ";".join(sorted(set(r))))
    )
    measurements["rejection_reasons"] = measurements["measurement_id"].map(reasons)
    return measurements, flags_df


_DUP_KEY = [
    "sabio_entry_id",
    "parameter_type",
    "associated_species",
    "original_value",
    "original_unit",
]
_REPLICATE_KEY = [
    "accession", "parameter_type", "associated_species", "normalized_value",
    "ph", "temperature_c", "pubmed_id",
]  # fmt: skip


def _duplicate_flags(m: pd.DataFrame) -> pd.DataFrame:
    """Two kinds of duplicates:

    * the *same* SABIO-RK entry listing an identical parameter twice: an
      export artefact -> reject all but the first;
    * *different* entries with identical protein, value, conditions and paper:
      possibly the same measurement curated twice, *or* a genuine replicate.
      We cannot tell, so we warn and keep both.
    """
    out = []
    exact = m.duplicated(subset=_DUP_KEY, keep="first")
    for mid in m.loc[exact, "measurement_id"]:
        out.append(Flag(mid, "duplicate_source_row", REJECT, "identical row in same entry"))

    candidates = m[~exact & m["normalized_value"].notna() & m["accession"].notna()]
    cross = candidates.duplicated(subset=_REPLICATE_KEY, keep=False) & ~candidates.duplicated(
        subset=[*_REPLICATE_KEY, "sabio_entry_id"], keep=False
    )
    for mid in candidates.loc[cross, "measurement_id"]:
        out.append(
            Flag(
                mid, "possible_cross_entry_duplicate", WARNING, "same value/context in other entry"
            )
        )
    return pd.DataFrame([f.__dict__ for f in out], columns=list(Flag.__dataclass_fields__))
