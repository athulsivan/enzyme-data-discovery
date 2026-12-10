"""Command-line entry point.

    enzyme-discovery ingest --config configs/pilot.yaml
    enzyme-discovery curate --config configs/pilot.yaml
    enzyme-discovery report --config configs/pilot.yaml
    enzyme-discovery all    --config configs/pilot.yaml

(``python -m enzyme_discovery.cli ...`` works too.)
"""

from __future__ import annotations

import argparse
import json
import logging
import sys

from enzyme_discovery import __version__
from enzyme_discovery.audit import build_report
from enzyme_discovery.config import load_config
from enzyme_discovery.ingestion.http import CachedClient
from enzyme_discovery.pipeline import curate, ingest


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="enzyme-discovery", description=__doc__.splitlines()[0])
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    for name, help_ in [
        ("ingest", "download (or reuse cached) source data"),
        ("curate", "map identifiers, normalise units, run QC, write SQLite/Parquet"),
        ("report", "write the data audit report"),
        ("all", "ingest + curate + report"),
    ]:
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("--config", required=True)
        sp.add_argument("-v", "--verbose", action="store_true")
        if name in {"ingest", "all"}:
            sp.add_argument(
                "--offline", action="store_true", help="use cached responses only; never download"
            )
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    config = load_config(args.config)

    if args.command in {"ingest", "all"}:
        client = CachedClient(config.paths.raw, config.http, offline=args.offline)
        print(json.dumps(ingest(config, client), indent=2))
    if args.command in {"curate", "all"}:
        print(json.dumps(curate(config), indent=2))
    if args.command in {"report", "all"}:
        print(f"Report written to {build_report(config)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
