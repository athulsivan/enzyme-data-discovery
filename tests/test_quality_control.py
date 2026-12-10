import pytest

from enzyme_discovery.config import CurationSettings
from enzyme_discovery.curation.identifiers import map_accessions
from enzyme_discovery.curation.quality_control import build_measurements
from enzyme_discovery.ingestion.sabio_rk import parse_kinetic_laws
from enzyme_discovery.ingestion.uniprot import parse_entries


@pytest.fixture
def qc(sabio_tsv, uniprot_tsv):
    kin = parse_kinetic_laws(sabio_tsv)
    mapped = map_accessions(kin, parse_entries(uniprot_tsv))
    m, flags = build_measurements(mapped, CurationSettings())
    return kin, m, flags


def rules_for(flags, mid):
    return set(flags.loc[flags["measurement_id"] == mid, "rule"])


def test_nothing_is_silently_dropped(qc):
    kin, m, _ = qc
    assert len(m) == len(kin)
    assert m["measurement_id"].is_unique


def test_every_rejection_has_a_reason(qc):
    _, m, _ = qc
    rejected = m[m["status"] == "rejected"]
    assert rejected["rejection_reasons"].notna().all()
    assert m.loc[m["status"] == "retained", "rejection_reasons"].isna().all()


def test_clean_records_are_retained_and_normalised(qc):
    _, m, _ = qc
    row = m.set_index("measurement_id").loc["sabio:1002:2"]  # 1200 min^-1
    assert row["status"] == "retained"
    assert row["normalized_value"] == pytest.approx(20.0)
    assert row["original_value"] == "1200" and row["original_unit"] == "min^(-1)"


@pytest.mark.parametrize(
    ("mid", "rule"),
    [
        ("sabio:1005:6", "not_wildtype"),
        ("sabio:1006:7", "reported_as_range"),
        ("sabio:1006:7", "missing_ph"),
        ("sabio:1006:8", "unit_or_value_invalid"),
        ("sabio:1006:9", "parameter_out_of_scope"),
        ("sabio:1007:10", "nonpositive_value"),
        ("sabio:1007:11", "km_without_substrate"),
        ("sabio:1008:12", "missing_temperature"),
        ("sabio:1009:14", "duplicate_source_row"),
    ],
)
def test_rules_fire(qc, mid, rule):
    assert rule in rules_for(qc[2], mid)


def test_cross_entry_duplicates_are_warned_not_removed(qc):
    _, m, flags = qc
    # entry 1001 and 1009 report the same kcat for the same protein/paper/conditions
    assert "possible_cross_entry_duplicate" in rules_for(flags, "sabio:1001:0")
    assert m.set_index("measurement_id").loc["sabio:1001:0", "status"] == "retained"


def test_missing_context_can_be_downgraded_to_warning(sabio_tsv, uniprot_tsv):
    mapped = map_accessions(parse_kinetic_laws(sabio_tsv), parse_entries(uniprot_tsv))
    _, flags = build_measurements(mapped, CurationSettings(require_ph=False))
    sev = flags[(flags["measurement_id"] == "sabio:1006:7") & (flags["rule"] == "missing_ph")]
    assert sev["severity"].tolist() == ["warning"]
