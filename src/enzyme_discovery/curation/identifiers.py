"""Linking kinetic records to UniProt proteins.

SABIO-RK lists zero, one or several UniProt accessions per kinetic law
(space-separated). We only accept a mapping when exactly one valid
accession is given *and* UniProt returns that entry. Everything else is kept
but labelled, so the audit can report how much data each rule costs.
"""

from __future__ import annotations

from enum import StrEnum

import pandas as pd

from enzyme_discovery.ingestion.uniprot import is_valid_accession


class MappingStatus(StrEnum):
    MAPPED = "mapped"
    NO_ACCESSION = "no_accession"
    INVALID_ACCESSION = "invalid_accession"
    AMBIGUOUS = "ambiguous_multiple_accessions"
    NOT_IN_UNIPROT = "accession_not_returned_by_uniprot"
    ORGANISM_MISMATCH = "organism_mismatch"


def split_accessions(raw: object) -> list[str]:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)) or raw is pd.NA:
        return []
    parts = str(raw).replace(";", " ").replace(",", " ").split()
    seen: dict[str, None] = {}
    for p in parts:
        seen.setdefault(p.strip(), None)
    return list(seen)


def _organism_matches(sabio_org: object, uniprot_org: object) -> bool:
    """UniProt organism names carry strain/common-name suffixes, e.g.
    'Saccharomyces cerevisiae (strain ATCC 204508 / S288c) (Baker's yeast)'.
    Compare on genus + species only."""
    if not isinstance(sabio_org, str) or not isinstance(uniprot_org, str):
        return True  # cannot check -> do not reject; QC flags missing organism separately
    a = sabio_org.lower().split()[:2]
    b = uniprot_org.lower().split("(")[0].split()[:2]
    return a == b


def map_accessions(kinetics: pd.DataFrame, proteins: pd.DataFrame) -> pd.DataFrame:
    """Add ``accession`` and ``mapping_status`` columns to ``kinetics``."""
    known = set(proteins["accession"].dropna()) if not proteins.empty else set()
    org_by_acc = (
        dict(zip(proteins["accession"], proteins["organism"], strict=False))
        if "organism" in proteins
        else {}
    )

    accessions: list[object] = []
    statuses: list[str] = []
    organisms = kinetics["organism"] if "organism" in kinetics else [None] * len(kinetics)
    for raw, organism in zip(kinetics["uniprot_ids_raw"], organisms, strict=True):
        ids = split_accessions(raw)
        if not ids:
            acc, status = pd.NA, MappingStatus.NO_ACCESSION
        elif len(ids) > 1:
            acc, status = pd.NA, MappingStatus.AMBIGUOUS
        elif not is_valid_accession(ids[0]):
            acc, status = pd.NA, MappingStatus.INVALID_ACCESSION
        elif ids[0] not in known:
            acc, status = pd.NA, MappingStatus.NOT_IN_UNIPROT
        elif not _organism_matches(organism, org_by_acc.get(ids[0])):
            acc, status = pd.NA, MappingStatus.ORGANISM_MISMATCH
        else:
            acc, status = ids[0], MappingStatus.MAPPED
        accessions.append(acc)
        statuses.append(str(status))

    out = kinetics.copy()
    out["accession"] = accessions
    out["mapping_status"] = statuses
    return out
