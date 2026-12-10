# Data directory

Nothing under `raw/`, `interim/` or `processed/` is committed. Every file can
be regenerated with `enzyme-discovery all --config configs/pilot.yaml`.

| Folder | Contents | Written by |
|---|---|---|
| `raw/<source>/` | Exact API response bodies (`*.body`) with a provenance sidecar (`*.meta.json`: URL, parameters, UTC retrieval time, HTTP status, SHA-256, UniProt release) | `ingest` |
| `interim/` | Parsed but uncurated tables, `provenance.jsonl`, `ingest_manifest.json` | `ingest` |
| `processed/` | `measurements_{all,curated,rejected}.parquet`, `quality_flags.parquet`, `proteins.parquet`, `enzyme_discovery.sqlite` | `curate` |

## Why not commit the data?

Source terms differ and redistribution needs checking per source before any
derived data is published:

* **UniProtKB**: CC BY 4.0, attribution required (<https://www.uniprot.org/help/license>).
* **SABIO-RK**: free for academic and non-commercial use; check the current
  terms of use before redistributing (<https://sabiork.h-its.org/>).
* **RCSB PDB**: PDB data are CC0 (<https://www.rcsb.org/pages/usage-policy>).

Re-running against the cache in `raw/` is byte-for-byte reproducible; a fresh
download may differ because the sources are updated. The provenance files
record which release and date each run used.
