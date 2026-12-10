# Test fixtures

These files mimic the *format* of SABIO-RK and UniProt TSV exports so the
test-suite and CI run fully offline (README §15).

* `sabio_rk_export.tsv`: **synthetic** kinetic records. Entry IDs, kinetic
  values, PubMed IDs and conditions are invented. Each row is designed to
  trigger one curation path (unit conversion, ambiguous mapping, range
  values, missing pH, duplicates, ...). Do not use them as data.
* `uniprot_entries.tsv`: four UniProt-style entries (ADH1/ADH2 yeast, human
  ADH1A, horse ADH1E). Accessions and organisms are real; sequences were
  typed from memory for test purposes and are **not** authoritative. Always
  use the live UniProt response for analysis.
