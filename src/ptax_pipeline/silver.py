from __future__ import annotations

import csv
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path

from .quality.source_check import GateReport, run_source_gate
from .transform import SILVER_FIELDS, SilverRecord, transform_records


def read_bronze_csv(path: Path) -> list[Mapping[str, str]]:
    with path.open(newline="", encoding="utf-8") as csvfile:
        return [dict(row) for row in csv.DictReader(csvfile)]


def deduplicate(records: Sequence[SilverRecord]) -> list[SilverRecord]:
    by_date: dict[date, SilverRecord] = {}
    for record in records:
        by_date[record["quote_date"]] = record
    return [by_date[date] for date in sorted(by_date)]


def build_silver(
    raw_records: Sequence[Mapping[str, object]],
    *,
    reference_date: date | None = None,
    run_gate: bool = True,
) -> tuple[list[SilverRecord], GateReport]:
    reports = (
        run_source_gate(raw_records, reference_date=reference_date) if run_gate else GateReport()
    )
    transformed = transform_records(raw_records)
    deduplicated = deduplicate(transformed)
    return deduplicated, reports


def write_silver(
    records: Sequence[SilverRecord],
    destination: Path,
) -> Path:
    Path(destination).parent.mkdir(parents=True, exist_ok=True)
    with Path(destination).open("w", newline="", encoding="utf-8") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=SILVER_FIELDS)
        writer.writeheader()
        for record in records:
            writer.writerow(
                {
                    "quote_date": record["quote_date"].isoformat(),
                    "buy_rate": record["buy_rate"],
                    "sell_rate": record["sell_rate"],
                    "spread": record["spread"],
                }
            )
    return destination
