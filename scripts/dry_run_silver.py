"""Dry run of the pipeline up to the Silver layer with synthetic records.

Exercises the source quality gate and the bronze -> silver transformation without
calling the BCB API, so CI can catch breakage in that path. Exits non-zero when
the gate fails or the transform raises.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from ptax_pipeline.silver import build_silver, write_silver

SAMPLE_RECORDS = [
    {
        "buy_price": "5.10",
        "sell_price": "5.11",
        "quote_datetime": "2026-06-05T10:00:00",
    },
    {
        "buy_price": "5.30",
        "sell_price": "5.31",
        "quote_datetime": "2026-06-06T10:00:00",
    },
]
REFERENCE_DATE = date(2026, 6, 8)


def main() -> int:
    silver_records, report = build_silver(SAMPLE_RECORDS, reference_date=REFERENCE_DATE)
    if not report.passed:
        for failure in report.failed:
            print(str(failure), file=sys.stderr)
        return 1

    with TemporaryDirectory() as tmp:
        destination = write_silver(
            silver_records,
            Path(tmp) / "usd_brl_silver_dry_run.csv",
        )
        with destination.open(encoding="utf-8") as handle:
            lines = handle.read().splitlines()

    print(
        f"Dry run OK: {len(silver_records)} silver records, "
        f"{len(lines) - 1} csv rows written, gate passed"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
