import pandas as pd
import pytest

from enzyme_discovery.curation.identifiers import MappingStatus, map_accessions, split_accessions
from enzyme_discovery.ingestion.sabio_rk import parse_kinetic_laws
from enzyme_discovery.ingestion.uniprot import is_valid_accession, parse_entries, sequence_hash


@pytest.mark.parametrize("acc", ["P00330", "Q9Y6K9", "A0A000ZZZ9", "O15527"])
def test_valid_accessions(acc):
    assert is_valid_accession(acc)


@pytest.mark.parametrize("acc", ["", "P0033", "ADH1_YEAST", "1.1.1.1", "p00330"])
def test_invalid_accessions(acc):
    assert not is_valid_accession(acc)


def test_split_accessions_handles_separators_and_duplicates():
    assert split_accessions("P00330 P00331;P00330") == ["P00330", "P00331"]
    assert split_accessions(pd.NA) == []
    assert split_accessions(None) == []


def test_sequence_hash_is_case_and_whitespace_insensitive():
    assert sequence_hash("mkv\n") == sequence_hash("MKV")


@pytest.fixture
def mapped(sabio_tsv, uniprot_tsv):
    kin = parse_kinetic_laws(sabio_tsv)
    prot = parse_entries(uniprot_tsv)
    return map_accessions(kin, prot).set_index("sabio_entry_id")["mapping_status"]


@pytest.mark.parametrize(
    ("entry", "status"),
    [
        ("1001", MappingStatus.MAPPED),
        ("1003", MappingStatus.NO_ACCESSION),
        ("1004", MappingStatus.AMBIGUOUS),
        ("1008", MappingStatus.NOT_IN_UNIPROT),
        ("1010", MappingStatus.ORGANISM_MISMATCH),
    ],
)
def test_mapping_status(mapped, entry, status):
    assert set(mapped.loc[[entry]]) == {status}


def test_organism_match_ignores_strain_suffix(mapped):
    # SABIO says "Saccharomyces cerevisiae"; UniProt adds "(strain ATCC 204508 / S288c)".
    assert (mapped.loc[["1001"]] == MappingStatus.MAPPED).all()


def test_parser_rejects_unexpected_headers():
    with pytest.raises(ValueError, match="missing expected columns"):
        parse_kinetic_laws("foo\tbar\n1\t2\n")


def test_parser_keeps_text_and_missing_values(sabio_tsv):
    df = parse_kinetic_laws(sabio_tsv)
    assert df["start_value"].map(type).eq(str).all()  # no silent float coercion
    assert df.loc[df["sabio_entry_id"] == "1003", "uniprot_ids_raw"].isna().all()
