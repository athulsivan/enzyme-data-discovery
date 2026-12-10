"""End-to-end: ingest -> curate -> report, fully offline."""

import sqlite3

import pandas as pd

from enzyme_discovery.audit import build_report
from enzyme_discovery.config import HttpSettings
from enzyme_discovery.ingestion.http import CachedClient
from enzyme_discovery.pipeline import curate, ingest


def run(config, session):
    client = CachedClient(
        config.paths.raw, HttpSettings(min_interval_s=0), session=session, sleep=lambda s: None
    )
    manifest = ingest(config, client)
    counts = curate(config)
    report = build_report(config)
    return manifest, counts, report


def test_end_to_end(config, fake_session):
    manifest, counts, report = run(config, fake_session)

    assert manifest["sabio_rows"] == 16
    # P00330, P00331, P07327, P00327, A0A000ZZZ9 cited; the last does not exist
    assert manifest["accessions_cited"] == 5
    assert manifest["uniprot_entries"] == 4
    assert counts["retained"] + counts["rejected"] == counts["measurements"] == 16

    db = sqlite3.connect(config.paths.processed / "enzyme_discovery.sqlite")
    assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    orphans = db.execute(
        "SELECT COUNT(*) FROM measurements m LEFT JOIN provenance p ON m.source_id = p.source_id "
        "WHERE p.source_id IS NULL"
    ).fetchone()[0]
    assert orphans == 0, "every measurement must trace to a raw response"
    assert db.execute("SELECT COUNT(*) FROM measurements").fetchone()[0] == 16

    text = report.read_text()
    assert "Retention waterfall" in text
    assert "raw parameter rows | 16" in text


def test_rerun_uses_cache(config, fake_session):
    run(config, fake_session)
    n_calls = len(fake_session.calls)
    run(config, fake_session)
    assert len(fake_session.calls) == n_calls


def test_curated_parquet_has_only_retained(config, fake_session):
    run(config, fake_session)
    cur = pd.read_parquet(config.paths.processed / "measurements_curated.parquet")
    assert (cur["status"] == "retained").all()
    assert cur["normalized_value"].gt(0).all()
    assert cur["accession"].notna().all()
