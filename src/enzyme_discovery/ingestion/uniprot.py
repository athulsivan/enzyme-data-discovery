"""UniProtKB REST client.

We only fetch accessions that SABIO-RK explicitly cites. Sequences are never
inferred from an EC number, because one EC number spans many unrelated
protein families.

API docs: https://www.uniprot.org/api-documentation
"""

from __future__ import annotations

import hashlib
import io
import re
from collections.abc import Iterable, Iterator, Sequence

import pandas as pd

from enzyme_discovery.ingestion.http import CachedClient, Provenance

SOURCE = "uniprot"
SEARCH_URL = "https://rest.uniprot.org/uniprotkb/search"

# Official accession pattern from https://www.uniprot.org/help/accession_numbers
ACCESSION_RE = re.compile(
    r"^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})$"
)

COLUMN_MAP = {
    "Entry": "accession",
    "Entry Name": "entry_name",
    "Protein names": "protein_name",
    "Organism": "organism",
    "Organism (ID)": "taxonomy_id",
    "EC number": "ec_numbers",
    "Sequence": "sequence",
    "Length": "length",
}


def is_valid_accession(value: str) -> bool:
    return bool(ACCESSION_RE.match(value.strip()))


def sequence_hash(sequence: str) -> str:
    """Stable identifier for identical sequences (used later for grouping)."""
    return hashlib.sha256(sequence.strip().upper().encode()).hexdigest()


def _batches(items: Sequence[str], size: int) -> Iterator[Sequence[str]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


def fetch_entries(
    client: CachedClient,
    accessions: Iterable[str],
    fields: Sequence[str],
    batch_size: int = 100,
) -> list[tuple[str, Provenance]]:
    """Fetch TSV records for ``accessions`` in batches (sorted, deduplicated so
    the cache keys are stable between runs)."""
    unique = sorted({a.strip() for a in accessions if a and is_valid_accession(a)})
    out = []
    for batch in _batches(unique, batch_size):
        query = " OR ".join(f"accession:{a}" for a in batch)
        resp = client.request(
            SOURCE,
            "GET",
            SEARCH_URL,
            params={
                "query": query,
                "format": "tsv",
                "fields": ",".join(fields),
                "size": 500,
            },
        )
        out.append((resp.text, resp.provenance))
    return out


def parse_entries(tsv: str, provenance: Provenance | None = None) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(tsv), sep="\t", dtype=str, keep_default_na=False)
    df = df.rename(columns=COLUMN_MAP).replace({"": pd.NA})
    if "sequence" in df.columns:
        df["sequence_hash"] = df["sequence"].map(
            lambda s: sequence_hash(s) if isinstance(s, str) else pd.NA
        )
    df["source_cache_key"] = provenance.cache_key if provenance else pd.NA
    if provenance is not None:
        df["uniprot_release"] = provenance.headers.get("x-uniprot-release", pd.NA)
    return df
