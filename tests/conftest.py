"""Shared fixtures: a fake HTTP session that serves local TSV files, so the
whole pipeline can be exercised without network access."""

from __future__ import annotations

import io
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import pytest

from enzyme_discovery.config import load_config

FIXTURES = Path(__file__).parent / "fixtures"
REPO = Path(__file__).parent.parent


@dataclass
class FakeResponse:
    text: str
    status_code: int = 200
    headers: dict = field(default_factory=lambda: {"Content-Type": "text/plain"})

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeSession:
    """Routes requests by host. UniProt queries are answered by filtering the
    fixture to the requested accessions, like the real API."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict]] = []
        self.sabio = (FIXTURES / "sabio_rk_export.tsv").read_text()
        self.uniprot = pd.read_csv(FIXTURES / "uniprot_entries.tsv", sep="\t", dtype=str)

    def request(self, method, url, params=None, **kwargs):
        self.calls.append((method, url, params or {}))
        if "sabiork" in url:
            return FakeResponse(self.sabio)
        if "uniprot" in url:
            wanted = set(re.findall(r"accession:(\S+)", params["query"]))
            buf = io.StringIO()
            self.uniprot[self.uniprot["Entry"].isin(wanted)].to_csv(buf, sep="\t", index=False)
            return FakeResponse(
                buf.getvalue(), headers={"X-UniProt-Release": "2026_TEST", "Content-Type": "tsv"}
            )
        raise AssertionError(f"unexpected URL {url}")


@pytest.fixture
def fake_session() -> FakeSession:
    return FakeSession()


@pytest.fixture
def config(tmp_path):
    shutil.copy(REPO / "configs" / "pilot.yaml", tmp_path / "pilot.yaml")
    return load_config(tmp_path / "pilot.yaml", root=tmp_path)


@pytest.fixture
def sabio_tsv() -> str:
    return (FIXTURES / "sabio_rk_export.tsv").read_text()


@pytest.fixture
def uniprot_tsv() -> str:
    return (FIXTURES / "uniprot_entries.tsv").read_text()
