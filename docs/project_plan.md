# Enzyme Data Integration and Predictive Modelling

A reproducible Python project for integrating public enzyme kinetics, protein sequences and structural annotations to support data-driven enzyme discovery.

**Author:** Athul Sivan, PhD  
**Status:** Planned portfolio project — implementation and results pending.

## 1. Motivation

Enzyme activity depends on protein sequence, substrate identity and experimental conditions. Measurements from different studies are often difficult to compare because identifiers, units and assay protocols differ. This project will develop a traceable data pipeline that converts heterogeneous records into a curated dataset suitable for exploratory analysis and predictive modelling.

The focus is scientific data quality and reproducibility, not simply maximizing model accuracy.

## 2. Research questions

- Can kinetic measurements be linked reliably to protein sequences and structural annotations?
- How much data is lost during identifier mapping, unit conversion and quality filtering?
- Do sequence-derived features improve prediction of catalytic turnover beyond simple baselines?
- Can uncertainty-based candidate selection improve sample efficiency in a retrospective active learning simulation?

## 3. Scope

Start with wild-type, naturally occurring alcohol dehydrogenases (EC 1.1.1.1), a biocatalytically relevant enzyme group. First audit data availability; an EC number alone does not establish a single homologous protein family. Restrict the modelling subset to a coherent sequence family and comparable substrate/cofactor/reaction-direction context where feasible.

The primary prediction target is `log10(kcat / (1 s^-1))`. Analyze Km separately, retaining the relevant substrate identity. Do not equate Km with binding affinity or infer kcat from Vmax unless active enzyme concentration and measurement conventions are known.

If the pilot dataset is too small for meaningful grouped validation, report the curation findings and defer predictive modelling rather than expanding scope without scientific justification.

## 4. Data sources

| Source | Intended use | Documentation |
|---|---|---|
| UniProtKB | Protein accessions, sequences, taxonomy and functional annotations | [REST API](https://www.uniprot.org/api-documentation) |
| SABIO-RK | Kinetic parameters, reaction context, assay conditions and literature provenance | [Export API](https://sabiork.h-its.org/export-api/) |
| RCSB PDB | Experimental structure identifiers, chain mapping and structural metadata | [Web APIs](https://www.rcsb.org/docs/programmatic-access/web-apis-overview) |

Use public data only. Check each source's attribution, redistribution and usage terms before committing data. Store retrieval dates, queries, source identifiers and checksums. Cache downloads and respect service rate limits. No proprietary Bayer data is used; this project is independent and unaffiliated with Bayer.

## 5. Pipeline architecture

```mermaid
flowchart TD
    A[UniProtKB sequences] --> D[Raw source snapshots]
    B[SABIO-RK kinetics] --> D
    C[RCSB PDB metadata] --> D
    D --> E[Normalize identifiers and units]
    E --> F[Validate assay context and provenance]
    F --> G[Curated SQLite database and Parquet tables]
    F --> H[Rejected records and QC report]
    G --> I[Exploratory analysis]
    G --> J[Sequence features and grouped splits]
    J --> K[Baseline and regression models]
    K --> L[Held-out evaluation]
    K --> M[Retrospective active learning simulation]
```

## 6. Repository structure

```text
enzyme-data-discovery/
├── README.md
├── LICENSE
├── .gitignore
├── pyproject.toml
├── requirements-lock.txt
├── configs/
│   └── pilot.yaml
├── data/
│   ├── README.md
│   ├── raw/                  # ignored by Git
│   ├── interim/              # ignored by Git
│   └── processed/            # ignored by Git
├── src/enzyme_discovery/
│   ├── __init__.py
│   ├── cli.py
│   ├── ingestion/
│   │   ├── uniprot.py
│   │   ├── sabio_rk.py
│   │   └── rcsb.py
│   ├── curation/
│   │   ├── identifiers.py
│   │   ├── units.py
│   │   └── quality_control.py
│   ├── database.py
│   ├── features.py
│   ├── splits.py
│   ├── modelling.py
│   └── active_learning.py
├── notebooks/
│   ├── 01_data_audit.ipynb
│   ├── 02_exploratory_analysis.ipynb
│   └── 03_model_evaluation.ipynb
├── tests/
│   ├── fixtures/
│   ├── test_units.py
│   ├── test_mapping.py
│   └── test_splits.py
├── reports/
│   ├── data_dictionary.md
│   └── figures/
└── .github/workflows/ci.yml
```

This is the proposed structure, not an inventory of implemented files.

## 7. Data model

Use SQLite for relational integrity and Parquet for analytical exports.

| Table | Key fields |
|---|---|
| proteins | accession, sequence, sequence_hash, organism, taxonomy_id, EC number |
| assays | assay_id, protein_id (nullable for unresolved mappings), substrate_id, cofactor, reaction_direction, pH, temperature_C, enzyme_variant, source_id |
| measurements | measurement_id, assay_id, parameter_type, original_value, original_unit, normalized_value, normalized_unit, qualifier |
| structures | pdb_id, chain_id, protein_id, mapping_coverage, experimental_method, resolution |
| provenance | source_id, database, external_record_id, publication_id, retrieval_date, query, checksum |
| quality_flags | record_id, rule, severity, explanation |

Keep one row per reported kinetic measurement. A protein may have multiple assays and structures; do not flatten one-to-many relationships in a way that duplicates observations. Preserve raw values and source identifiers.

## 8. Data curation and quality control

- Map proteins using explicit accessions and verify organism, sequence and variant consistency. Never assign a sequence solely from an EC number.
- Preserve missing values and qualifiers; do not silently turn missing measurements into zeros.
- Normalize kcat to s^-1, Km to M and temperature to degrees Celsius. Example: 120 min^-1 = 2 s^-1; 0.5 mM = 0.0005 M.
- Flag nonpositive kinetic values, incompatible units, ambiguous mappings and missing critical assay context.
- Retain pH, temperature, substrates, cofactors, reaction direction and experimental provenance.
- Detect duplicate source measurements without removing genuine independent replicates.
- Keep rejected records with explicit exclusion reasons.
- Report source coverage, mapping success, missingness, duplicate counts and retained record counts.

## 9. Exploratory analysis

Planned figures:

1. Data retention waterfall from raw records to modelling subset.
2. Missingness heatmap for assay conditions.
3. Distributions of log-transformed kcat and Km (separately).
4. Kinetic measurements versus pH and temperature, stratified by substrate.
5. Sequence-family and organism coverage.
6. Structural annotation coverage.

## 10. Predictive modelling

### Features

Start with protein length, amino-acid composition, molecular weight and physicochemical descriptors. Add assay context (pH, temperature, substrate and cofactor) only when available at prediction time. Compare sequence-only and sequence-plus-context models. Optional future extension: pretrained protein embeddings or validated structural features.

### Models

- Median predictor (baseline).
- Regularized linear regression.
- Random forest regression.

### Validation

- Group by protein sequence similarity using a documented clustering method and threshold (e.g., MMseqs2 at 40% sequence identity with explicit coverage settings).
- Keep identical and closely related sequences together; audit cross-split similarity.
- Check shared publication/assay provenance for leakage; use publication-based sensitivity analysis where feasible.
- Fit preprocessing and tune hyperparameters only within training folds.
- Reserve a held-out test set; do not select models using test performance.
- Report MAE, RMSE and R² on log10 kcat, sample and group counts, and uncertainty where supported.
- Compare against baselines and document failure modes. If groups are insufficient, do not claim generalization.

## 11. Active learning simulation (optional extension)

Use only already measured public data as a retrospective oracle. Hide labels from the candidate pool until selected.

1. Reserve an untouched, grouped evaluation set.
2. Start from a small labelled training subset.
3. Fit an ensemble and estimate candidate uncertainty from prediction disagreement.
4. Select a fixed batch of high-uncertainty candidates.
5. Reveal their recorded labels, retrain and evaluate.
6. Repeat and compare with random sampling at equal label budgets over multiple seeds.

Report learning curves, variability and limitations. Ensemble disagreement is an uncertainty proxy, not guaranteed calibrated uncertainty. This simulation does not establish prospective wet-lab performance.

## 12. Technology stack

Python 3.11+, pandas, NumPy, requests, Biopython, scikit-learn, SQLite, PyArrow, matplotlib, pytest, Ruff, Git and GitHub Actions. Optional: MMseqs2 for sequence clustering, pretrained protein embeddings for later experiments.

## 13. Planned quickstart

The following commands describe the intended interface; they will work only after the package and CLI are implemented.

```bash
git clone https://github.com/athulsivan/enzyme-data-discovery.git
cd enzyme-data-discovery
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m enzyme_discovery.cli ingest --config configs/pilot.yaml
python -m enzyme_discovery.cli curate --config configs/pilot.yaml
python -m enzyme_discovery.cli report --config configs/pilot.yaml
python -m enzyme_discovery.cli train --config configs/pilot.yaml
python -m enzyme_discovery.cli active-learn --config configs/pilot.yaml
pytest
```

On Windows PowerShell, activate with `.venv\\Scripts\\Activate.ps1`. The clone URL is the proposed future repository URL.

## 14. Implementation roadmap

### Milestone 1 — Data ingestion and audit
- [ ] Create repository, environment, configuration and CI.
- [ ] Retrieve a small pilot dataset and cache source responses.
- [ ] Audit available kinetic measurements, protein mappings and assay context.
- [ ] Decide whether the proposed enzyme family supports modelling.

### Milestone 2 — Scientific data integration (minimum viable portfolio)
- [ ] Implement identifier mapping and unit normalization.
- [ ] Create SQLite schema and analytical exports.
- [ ] Add quality flags, provenance and automated tests.
- [ ] Generate a reproducible data quality report and figures.

### Milestone 3 — Predictive modelling
- [ ] Generate protein and assay-context features.
- [ ] Implement leakage-aware grouped validation.
- [ ] Compare simple baselines with regression models.
- [ ] Publish evaluation figures and limitations.

### Milestone 4 — Active learning
- [ ] Implement retrospective candidate selection.
- [ ] Compare uncertainty sampling with random selection.
- [ ] Document results and experimental limitations.

## 15. Reproducibility and acceptance criteria

- Every retained kinetic observation has a source identifier and traceable original value/unit.
- Every exclusion is recorded with a reason.
- Unit conversion, identifier mapping and split leakage checks have automated tests.
- CI runs offline tests using synthetic fixtures, not live API calls.
- A fresh environment can regenerate the curated dataset and QC report from documented inputs.
- Model evaluation, if feasible, includes a baseline and held-out grouped data.
- No fabricated results, unsupported performance claims or undocumented data redistribution.

## 16. Results

Not yet available. Add actual record counts, figures, validation metrics and active learning curves only after implementation.

## 17. Limitations

Public kinetic datasets contain heterogeneous assay protocols, incomplete conditions and potentially biased sampling. Structural coverage is incomplete. Reported kinetic measurements may not transfer to industrial process conditions. Predictive models and retrospective simulations cannot substitute for experimental validation.

## 18. References and acknowledgements

- UniProt API: https://www.uniprot.org/api-documentation
- SABIO-RK: https://sabiork.h-its.org/
- RCSB PDB APIs: https://www.rcsb.org/docs/programmatic-access/web-apis-overview
- UniProt API paper: https://doi.org/10.1093/nar/gkaf394
- SABIO-RK resource paper: https://doi.org/10.1093/nar/gkx1065

Add citations for the exact data releases and primary studies used during implementation.

## 19. License

Proposed: MIT for original project code. Third-party datasets retain their respective terms. Add a LICENSE file and dataset-specific attribution before public release.

## 20. Author

Athul Sivan, PhD — Computational and Experimental Biology

- GitHub: https://github.com/athulsivan
- LinkedIn: https://linkedin.com/in/athul-sivan
