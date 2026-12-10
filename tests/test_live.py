"""Smoke tests against the real APIs. Skipped by default (and in CI).

Run with:  ENZYME_LIVE_TESTS=1 pytest -m live
They catch upstream format changes (renamed columns, new endpoints) that the
offline fixtures cannot.
"""

import os

import pytest

from enzyme_discovery.config import HttpSettings, UniProtSettings
from enzyme_discovery.ingestion import sabio_rk, uniprot
from enzyme_discovery.ingestion.http import CachedClient

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.getenv("ENZYME_LIVE_TESTS"), reason="set ENZYME_LIVE_TESTS=1"),
]


@pytest.fixture
def client(tmp_path):
    return CachedClient(tmp_path, HttpSettings())


def test_sabio_export_has_expected_columns(client):
    text, prov = sabio_rk.fetch_kinetic_laws(
        client,
        'ECNumber:"1.1.1.1" AND EnzymeType:"wildtype" AND Organism:"Saccharomyces cerevisiae"',
    )
    df = sabio_rk.parse_kinetic_laws(text, prov)  # raises if headers changed
    assert len(df) > 0


def test_uniprot_returns_known_entry(client):
    [(text, prov)] = uniprot.fetch_entries(client, ["P00330"], UniProtSettings().fields)
    df = uniprot.parse_entries(text, prov)
    assert df["accession"].tolist() == ["P00330"]
    assert df["sequence"].str.len().iloc[0] > 300
