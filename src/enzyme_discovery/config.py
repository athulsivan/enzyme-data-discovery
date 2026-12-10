"""Typed loading of YAML run configurations.

Keeping configuration in a frozen dataclass (rather than passing raw dicts
around) means typos fail loudly at load time and every module sees the same,
immutable settings for a run.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class Paths:
    raw: Path
    interim: Path
    processed: Path
    reports: Path

    def ensure(self) -> None:
        for p in (self.raw, self.interim, self.processed, self.reports):
            p.mkdir(parents=True, exist_ok=True)


@dataclass(frozen=True)
class HttpSettings:
    user_agent: str = "enzyme-discovery/0.1"
    timeout_s: float = 60.0
    min_interval_s: float = 1.0
    max_retries: int = 3


@dataclass(frozen=True)
class SabioSettings:
    query: str
    parameter_types: tuple[str, ...] = ("kcat", "Km")


@dataclass(frozen=True)
class UniProtSettings:
    fields: tuple[str, ...] = (
        "accession",
        "id",
        "protein_name",
        "organism_name",
        "organism_id",
        "ec",
        "sequence",
        "length",
    )
    batch_size: int = 100


@dataclass(frozen=True)
class CurationSettings:
    require_temperature: bool = True
    require_ph: bool = True


@dataclass(frozen=True)
class Config:
    run_name: str
    paths: Paths
    sabio_rk: SabioSettings
    uniprot: UniProtSettings = field(default_factory=UniProtSettings)
    http: HttpSettings = field(default_factory=HttpSettings)
    curation: CurationSettings = field(default_factory=CurationSettings)
    source_text: str = ""

    @property
    def checksum(self) -> str:
        """SHA-256 of the config file, stored with every output for traceability."""
        return hashlib.sha256(self.source_text.encode()).hexdigest()


def load_config(path: str | Path, root: str | Path | None = None) -> Config:
    """Load a YAML config. Relative data paths are resolved against ``root``
    (default: the current working directory)."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    raw: dict[str, Any] = yaml.safe_load(text)
    base = Path(root) if root is not None else Path.cwd()

    p = raw["paths"]
    paths = Paths(**{k: base / p[k] for k in ("raw", "interim", "processed", "reports")})
    sabio = raw["sabio_rk"]
    uni = raw.get("uniprot", {})
    return Config(
        run_name=raw["run_name"],
        paths=paths,
        sabio_rk=SabioSettings(
            query=sabio["query"],
            parameter_types=tuple(sabio.get("parameter_types", ("kcat", "Km"))),
        ),
        uniprot=UniProtSettings(
            fields=tuple(uni.get("fields", UniProtSettings.fields)),
            batch_size=int(uni.get("batch_size", 100)),
        ),
        http=HttpSettings(**raw.get("http", {})),
        curation=CurationSettings(**raw.get("curation", {})),
        source_text=text,
    )
