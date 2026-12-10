"""SQLite storage with explicit schema.

Why SQLite *and* Parquet? SQLite enforces keys and relationships (one
protein -> many measurements; every measurement -> a provenance record),
which catches integration bugs. Parquet is the fast, typed format for
analysis in pandas. Both are written from the same DataFrames.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE provenance (
    source_id        TEXT PRIMARY KEY,   -- cache key of the raw response
    database         TEXT NOT NULL,
    method           TEXT NOT NULL,
    url              TEXT NOT NULL,
    query            TEXT,
    retrieval_date   TEXT NOT NULL,
    checksum         TEXT NOT NULL,
    source_release   TEXT
);

CREATE TABLE proteins (
    accession        TEXT PRIMARY KEY,
    entry_name       TEXT,
    protein_name     TEXT,
    organism         TEXT,
    taxonomy_id      INTEGER,
    ec_numbers       TEXT,
    sequence         TEXT NOT NULL,
    sequence_hash    TEXT NOT NULL,
    length           INTEGER,
    source_id        TEXT REFERENCES provenance(source_id)
);

CREATE TABLE measurements (
    measurement_id     TEXT PRIMARY KEY,
    sabio_entry_id     TEXT NOT NULL,
    accession          TEXT REFERENCES proteins(accession),  -- NULL when unmapped
    mapping_status     TEXT NOT NULL,
    organism           TEXT,
    parameter_type     TEXT NOT NULL,
    associated_species TEXT,
    original_value     TEXT,
    original_end_value TEXT,
    original_unit      TEXT,
    std_dev            TEXT,
    normalized_value   REAL,
    normalized_unit    TEXT,
    log10_value        REAL,
    ph                 REAL,
    temperature_c      REAL,
    enzyme_type        TEXT,
    substrates         TEXT,
    products           TEXT,
    pubmed_id          TEXT,
    status             TEXT NOT NULL CHECK (status IN ('retained', 'rejected')),
    rejection_reasons  TEXT,
    source_id          TEXT NOT NULL REFERENCES provenance(source_id)
);

CREATE TABLE quality_flags (
    measurement_id   TEXT NOT NULL REFERENCES measurements(measurement_id),
    rule             TEXT NOT NULL,
    severity         TEXT NOT NULL CHECK (severity IN ('reject', 'warning')),
    explanation      TEXT
);

CREATE INDEX idx_measurements_accession ON measurements(accession);
CREATE INDEX idx_flags_rule ON quality_flags(rule);
"""


def _insert(conn: sqlite3.Connection, table: str, df: pd.DataFrame) -> None:
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
    frame = df.reindex(columns=cols).astype(object).where(df.reindex(columns=cols).notna(), None)
    placeholders = ",".join("?" * len(cols))
    conn.executemany(
        f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders})",
        frame.itertuples(index=False, name=None),
    )


def write_database(
    path: Path,
    provenance: pd.DataFrame,
    proteins: pd.DataFrame,
    measurements: pd.DataFrame,
    flags: pd.DataFrame,
) -> None:
    """(Re)create the SQLite database. Foreign keys are enforced, so an
    orphaned measurement or flag raises instead of being written."""
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA)
        _insert(conn, "provenance", provenance)
        _insert(conn, "proteins", proteins.rename(columns={"source_cache_key": "source_id"}))
        _insert(
            conn, "measurements", measurements.rename(columns={"source_cache_key": "source_id"})
        )
        _insert(conn, "quality_flags", flags)
        conn.commit()
    finally:
        conn.close()
