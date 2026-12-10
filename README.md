# Enzyme Data Integration and Predictive Modelling

[![CI](https://github.com/athulsivan/enzyme-data-discovery/actions/workflows/ci.yml/badge.svg)](https://github.com/athulsivan/enzyme-data-discovery/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

A reproducible Python pipeline that integrates public enzyme kinetics
(SABIO-RK) with protein sequences (UniProtKB) into a curated, fully traceable
dataset for data-driven enzyme discovery. The pilot scope is wild-type
alcohol dehydrogenases (EC 1.1.1.1).

**Focus:** scientific data quality and reproducibility first; models only
where the data support them. The full research plan is in
[`docs/project_plan.md`](docs/project_plan.md).

> **Status: Milestone 1 (ingestion + audit) implemented.** No results are
> reported yet: numbers appear in `reports/` only after a real pilot run.

## What works today

| Stage | Command | What it does |
|---|---|---|
| Ingest | `enzyme-discovery ingest` | Queries SABIO-RK for EC 1.1.1.1 wild-type kinetic laws, then fetches **only the UniProt accessions SABIO-RK cites**. Every response is cached with a provenance sidecar (URL, query, UTC time, SHA-256, UniProt release). |
| Curate | `enzyme-discovery curate` | Maps measurements to proteins, normalises units (kcat to s⁻¹, Km to M, temperature to °C), runs named QC rules, writes Parquet + an SQLite database with enforced foreign keys. |
| Report | `enzyme-discovery report` | Generates a Markdown data audit: retention waterfall, mapping outcomes, missingness, flag counts, coverage of the retained set. |

## Quickstart

```bash
git clone https://github.com/athulsivan/enzyme-data-discovery.git
cd enzyme-data-discovery
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"

pytest                                             # offline, ~1 s
enzyme-discovery all --config configs/pilot.yaml   # live pilot run
enzyme-discovery all --config configs/pilot.yaml --offline   # re-run from cache only
```

For an exact environment: `pip install -r requirements-lock.txt && pip install -e . --no-deps`.

## Pipeline

```mermaid
flowchart LR
    A[SABIO-RK export] --> C[(data/raw cache + provenance)]
    B[UniProtKB entries] --> C
    C --> D[Parse to text-typed tables]
    D --> E[Map accessions]
    E --> F[Normalise units]
    F --> G[QC rules]
    G --> H[(measurements_curated)]
    G --> I[(measurements_rejected + reasons)]
    H & I --> J[SQLite + Parquet]
    J --> K[Data audit report]
```

## Design decisions

These are the choices that matter scientifically, and why:

1. **Never assign a sequence from an EC number.** One EC number spans
   unrelated protein families. A measurement is linked to a protein only when
   SABIO-RK cites exactly one valid accession, UniProt returns it, and the
   organisms agree on genus + species. Every other case gets a named
   `mapping_status` so the audit can count what each rule costs.
2. **Nothing is silently dropped.** Every source row ends up in
   `measurements_all` with `status = retained | rejected` and the list of
   rules that rejected it. Warnings (e.g. a possible duplicate) are stored
   but don't exclude.
3. **Missing is not zero.** All source columns are read as text; numbers are
   parsed in one place (`curation/units.py`), where blanks become `None` and
   unknown units become a reason string, never a guess. Km in mg/ml is
   rejected rather than converted, because that needs a molar mass.
4. **Duplicates vs replicates.** An identical row inside one SABIO-RK entry
   is an export artefact and is rejected. The same value from *different*
   entries could be one paper curated twice or a genuine replicate, so it is
   flagged as a warning and kept.
5. **Reproducible by construction.** HTTP responses are cached under a hash
   of the request; re-runs read the cache (`--offline` enforces it). The
   config file's SHA-256 and package version are written into every report.
6. **Tests never touch the network.** API clients take an injectable session.
   CI uses a fake session that serves synthetic fixtures; opt-in live smoke
   tests (`ENZYME_LIVE_TESTS=1 pytest -m live`) catch upstream format changes.
7. **SQLite *and* Parquet.** SQLite enforces relationships (every measurement
   traces to a raw response via a foreign key); Parquet is the fast format
   for analysis.

## Repository layout

```text
configs/pilot.yaml            run configuration (query, paths, QC strictness)
src/enzyme_discovery/
  cli.py                      `enzyme-discovery` command
  config.py                   typed, immutable config loading
  pipeline.py                 ingest and curate stages
  audit.py                    Markdown data-audit report
  database.py                 SQLite schema + writer
  ingestion/http.py           cached, rate-limited HTTP client with provenance
  ingestion/sabio_rk.py       SABIO-RK export client + parser
  ingestion/uniprot.py        UniProt REST client + parser
  curation/units.py           unit normalisation (pure functions)
  curation/identifiers.py     accession mapping
  curation/quality_control.py QC rules and duplicate detection
tests/                        77 offline tests + synthetic fixtures
data/README.md                data layout, licences, why data aren't committed
reports/data_dictionary.md    column-level documentation
docs/project_plan.md          full research plan and roadmap
```

## Roadmap

- [x] **M1** Repository, environment, config, CI
- [x] **M1** Cached SABIO-RK + UniProt ingestion with provenance
- [x] **M1** Unit normalisation, identifier mapping, QC rules, tests
- [ ] **M1** Run the live pilot and decide whether EC 1.1.1.1 supports modelling
- [ ] **M2** RCSB PDB structure mapping; QC figures (waterfall, missingness)
- [ ] **M3** Sequence features, MMseqs2-grouped splits, baselines vs regression
- [ ] **M4** Retrospective active-learning simulation

## Data sources and licences

UniProtKB (CC BY 4.0), SABIO-RK (academic/non-commercial terms), RCSB PDB
(CC0). See [`data/README.md`](data/README.md). Public data only;
no proprietary Bayer data are used; this project is independent and unaffiliated with Bayer.

## Author

Athul Sivan, PhD · [GitHub](https://github.com/athulsivan) · [LinkedIn](https://linkedin.com/in/athul-sivan)

Code is MIT-licensed; third-party data keep their own terms.
