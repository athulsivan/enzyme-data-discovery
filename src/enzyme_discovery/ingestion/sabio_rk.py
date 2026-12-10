"""SABIO-RK kinetic-law export.

SABIO-RK exposes a REST endpoint that returns one TSV row *per kinetic
parameter* of each kinetic law (entry). We request a fixed set of fields and
rename SABIO-RK's column headers to snake_case so downstream code never
depends on the source's spelling.

API docs: https://sabiork.h-its.org/layouts/content/docuRESTfulWeb/RESTWebserviceIntro.gsp

Known risk (unverified): a third-party client (ToolUniverse) reports that
parts of the legacy ``/sabioRestWebServices`` API were retired in 2025 in
favour of a Solr endpoint (``/api/ft/proxy-select``). The first live run, or
``ENZYME_LIVE_TESTS=1 pytest -m live``, will show whether this export still
works; if not, only this module needs replacing, since everything downstream
consumes the parsed, renamed columns.
"""

from __future__ import annotations

import io

import pandas as pd

from enzyme_discovery.ingestion.http import CachedClient, Provenance

SOURCE = "sabio_rk"
EXPORT_URL = "https://sabiork.h-its.org/sabioRestWebServices/kineticlawsExportTsv"

REQUEST_FIELDS: tuple[str, ...] = (
    "EntryID",
    "Organism",
    "UniprotID",
    "ECNumber",
    "Enzymename",
    "EnzymeType",
    "Substrate",
    "Product",
    "pH",
    "Temperature",
    "PubMedID",
    "Parameter",  # expands to parameter.type/.associatedSpecies/.startValue/...
)

# Source header -> our column name. Matching is case-insensitive.
COLUMN_MAP: dict[str, str] = {
    "entryid": "sabio_entry_id",
    "organism": "organism",
    "uniprotid": "uniprot_ids_raw",
    "ecnumber": "ec_number",
    "enzymename": "enzyme_name",
    "enzymetype": "enzyme_type",
    "substrate": "substrates",
    "product": "products",
    "ph": "ph",
    "temperature": "temperature_raw",
    "pubmedid": "pubmed_id",
    "parameter.type": "parameter_type",
    "parameter.associatedspecies": "associated_species",
    "parameter.startvalue": "start_value",
    "parameter.endvalue": "end_value",
    "parameter.standarddeviation": "std_dev",
    "parameter.unit": "unit",
}
REQUIRED = ("sabio_entry_id", "parameter_type", "start_value", "unit")


def fetch_kinetic_laws(client: CachedClient, query: str) -> tuple[str, Provenance]:
    """Return the raw TSV export for ``query`` plus its provenance record."""
    resp = client.request(
        SOURCE,
        "POST",
        EXPORT_URL,
        params={"fields[]": list(REQUEST_FIELDS), "q": query},
    )
    return resp.text, resp.provenance


def parse_kinetic_laws(tsv: str, provenance: Provenance | None = None) -> pd.DataFrame:
    """Parse a SABIO-RK TSV export into a tidy frame (one row per parameter).

    Everything is read as text: we never want pandas to silently coerce
    "1e-3" vs "0.001" or turn empty cells into 0. Numeric parsing happens in
    :mod:`enzyme_discovery.curation.units`, where failures become QC flags.
    """
    if not tsv.strip():
        return pd.DataFrame(columns=[*COLUMN_MAP.values(), "source_cache_key", "row_in_source"])
    df = pd.read_csv(io.StringIO(tsv), sep="\t", dtype=str, keep_default_na=False)
    rename = {
        c: COLUMN_MAP[c.strip().lower()] for c in df.columns if c.strip().lower() in COLUMN_MAP
    }
    df = df.rename(columns=rename)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(
            f"SABIO-RK export is missing expected columns {missing}; got {list(df.columns)}. "
            "The API's header names may have changed: update COLUMN_MAP."
        )
    df = df.replace({"": pd.NA})
    df["row_in_source"] = range(len(df))
    df["source_cache_key"] = provenance.cache_key if provenance else pd.NA
    return df
