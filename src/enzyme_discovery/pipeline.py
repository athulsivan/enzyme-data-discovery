"""Pipeline stages: ``ingest`` -> ``curate`` -> ``report``.

Each stage reads the previous stage's files from disk rather than holding
state in memory, so stages can be re-run independently and every
intermediate artefact can be inspected.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from enzyme_discovery import __version__
from enzyme_discovery.config import Config
from enzyme_discovery.curation.identifiers import map_accessions, split_accessions
from enzyme_discovery.curation.quality_control import build_measurements
from enzyme_discovery.database import write_database
from enzyme_discovery.ingestion import sabio_rk, uniprot
from enzyme_discovery.ingestion.http import CachedClient, Provenance

log = logging.getLogger(__name__)

SABIO_FILE = "sabio_kinetics.parquet"
UNIPROT_FILE = "uniprot_proteins.parquet"
PROVENANCE_FILE = "provenance.jsonl"


def _write_provenance(records: list[Provenance], path: Path) -> None:
    with path.open("w", encoding="utf-8") as fh:
        for p in records:
            fh.write(json.dumps(asdict(p)) + "\n")


def ingest(config: Config, client: CachedClient) -> dict[str, int]:
    config.paths.ensure()
    tsv, sabio_prov = sabio_rk.fetch_kinetic_laws(client, config.sabio_rk.query)
    kinetics = sabio_rk.parse_kinetic_laws(tsv, sabio_prov)
    log.info("SABIO-RK: %d parameter rows (%s)", len(kinetics), sabio_prov.cache_key)

    accessions = {a for raw in kinetics.get("uniprot_ids_raw", []) for a in split_accessions(raw)}
    uni_results = uniprot.fetch_entries(
        client, accessions, config.uniprot.fields, config.uniprot.batch_size
    )
    frames = [uniprot.parse_entries(text, prov) for text, prov in uni_results]
    proteins = (
        pd.concat(frames, ignore_index=True).drop_duplicates("accession")
        if frames
        else pd.DataFrame(columns=["accession", "organism", "sequence", "sequence_hash"])
    )
    log.info("UniProt: %d of %d cited accessions returned", len(proteins), len(accessions))

    kinetics.to_parquet(config.paths.interim / SABIO_FILE, index=False)
    proteins.to_parquet(config.paths.interim / UNIPROT_FILE, index=False)
    _write_provenance(
        [sabio_prov, *(p for _, p in uni_results)], config.paths.interim / PROVENANCE_FILE
    )
    manifest = {
        "run_name": config.run_name,
        "package_version": __version__,
        "config_sha256": config.checksum,
        "ingested_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "sabio_rows": len(kinetics),
        "accessions_cited": len(accessions),
        "uniprot_entries": len(proteins),
    }
    (config.paths.interim / "ingest_manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def _provenance_table(path: Path) -> pd.DataFrame:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        p = json.loads(line)
        query = p["params"].get("q") or p["params"].get("query")
        rows.append(
            {
                "source_id": p["cache_key"],
                "database": p["source"],
                "method": p["method"],
                "url": p["url"],
                "query": query,
                "retrieval_date": p["retrieved_at"],
                "checksum": p["sha256"],
                "source_release": p["headers"].get("x-uniprot-release"),
            }
        )
    return pd.DataFrame(rows).drop_duplicates("source_id")


def curate(config: Config) -> dict[str, int]:
    interim, processed = config.paths.interim, config.paths.processed
    processed.mkdir(parents=True, exist_ok=True)
    kinetics = pd.read_parquet(interim / SABIO_FILE)
    proteins = pd.read_parquet(interim / UNIPROT_FILE)
    provenance = _provenance_table(interim / PROVENANCE_FILE)

    mapped = map_accessions(kinetics, proteins)
    measurements, flags = build_measurements(
        mapped, config.curation, config.sabio_rk.parameter_types
    )

    retained = measurements[measurements["status"] == "retained"]
    rejected = measurements[measurements["status"] == "rejected"]
    measurements.to_parquet(processed / "measurements_all.parquet", index=False)
    retained.to_parquet(processed / "measurements_curated.parquet", index=False)
    rejected.to_parquet(processed / "measurements_rejected.parquet", index=False)
    flags.to_parquet(processed / "quality_flags.parquet", index=False)
    proteins.to_parquet(processed / "proteins.parquet", index=False)
    write_database(processed / "enzyme_discovery.sqlite", provenance, proteins, measurements, flags)
    return {"measurements": len(measurements), "retained": len(retained), "rejected": len(rejected)}
