# Data dictionary

Tables written by `enzyme-discovery curate` (Parquet and SQLite share columns).

## measurements

One row per kinetic parameter reported by SABIO-RK. Nothing is dropped:
`status` says whether a row is in the curated set.

| Column | Type | Meaning |
|---|---|---|
| measurement_id | text | `sabio:<entry id>:<row in source export>`, stable for a given snapshot |
| sabio_entry_id | text | SABIO-RK kinetic law ID |
| accession | text, nullable | UniProt accession; NULL unless `mapping_status = mapped` |
| mapping_status | text | `mapped`, `no_accession`, `ambiguous_multiple_accessions`, `invalid_accession`, `accession_not_returned_by_uniprot`, `organism_mismatch` |
| organism | text | Organism as reported by SABIO-RK |
| parameter_type | text | e.g. `kcat`, `Km` (others are out of pilot scope) |
| associated_species | text | Substrate/cofactor the parameter refers to (required for Km) |
| original_value / original_end_value / original_unit | text | Exactly as exported; end value is set when a range was reported |
| std_dev | text | Reported standard deviation, unconverted |
| normalized_value / normalized_unit | real / text | kcat in `s^-1`, Km in `M` |
| log10_value | real | log10(normalized_value); NULL for non-positive values |
| ph, temperature_c | real | Assay conditions (temperature in °C) |
| enzyme_type | text | SABIO-RK enzyme type (wildtype / mutant description) |
| substrates, products | text | Reaction participants, `;`-separated |
| pubmed_id | text | Primary literature reference |
| status | text | `retained` or `rejected` |
| rejection_reasons | text | `;`-separated QC rules with severity `reject` |
| source_id (SQLite) / source_cache_key (Parquet) | text | Key of the raw response in `data/raw` and in `provenance` |

## quality_flags

| Column | Meaning |
|---|---|
| measurement_id | FK to measurements |
| rule | QC rule name (see `curation/quality_control.py`) |
| severity | `reject` (excluded) or `warning` (kept, filterable) |
| explanation | Human-readable detail |

## proteins

UniProt entries for accessions cited by SABIO-RK: `accession`, `entry_name`,
`protein_name`, `organism`, `taxonomy_id`, `ec_numbers`, `sequence`,
`sequence_hash` (SHA-256 of the upper-cased sequence), `length`, `uniprot_release`.

## provenance

`source_id`, `database`, `method`, `url`, `query`, `retrieval_date` (UTC),
`checksum` (SHA-256 of the response body), `source_release`.
