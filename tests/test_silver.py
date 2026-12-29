from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from ptax_pipeline.ingestion import RawRecord
from ptax_pipeline.quality.source_check import QualityGateError
from ptax_pipeline.silver import build_silver, deduplicate, read_bronze_csv, write_silver
from ptax_pipeline.transform import TransformError, transform_records

REF = date(2026, 6, 6)


def _raw_ok() -> list[RawRecord]:
    return [
        {
            "buy_price": 5.1,
            "sell_price": 5.11,
            "quote_datetime": "2026-06-05T00:00:00",
        },
        {
            "buy_price": 5.2,
            "sell_price": 5.22,
            "quote_datetime": "2026-06-06T00:00:00",
        },
    ]


def test_duplicate_keeps_one_per_day() -> None:
    transformed = transform_records(
        [
            {
                "buy_price": 5.1,
                "sell_price": 5.11,
                "quote_datetime": "2026-06-05T00:00:00",
            },
            {
                "buy_price": 5.2,
                "sell_price": 5.22,
                "quote_datetime": "2026-06-05T00:00:00",
            },
        ]
    )
    result = deduplicate(transformed)

    assert len(result) == 1
    assert result[0]["quote_date"] == date(2026, 6, 5)


def test_build_silver_applies_gate_and_transform() -> None:
    silver, report = build_silver(_raw_ok(), reference_date=REF)

    assert report.passed
    assert [r["quote_date"] for r in silver] == [date(2026, 6, 5), date(2026, 6, 6)]
    assert all(isinstance(r["buy_rate"], float) for r in silver)


def test_build_silver_block_bad_data_at_gate() -> None:
    bad = [{"buy_price": 5.1}]
    with pytest.raises(QualityGateError):
        _ = build_silver(bad, reference_date=REF)


def test_build_silver_report_contains_all_gate_checks() -> None:
    _, report = build_silver(_raw_ok(), reference_date=REF)

    assert [r.name for r in report.results] == [
        "schema_drift",
        "volume",
        "completeness",
        "freshness",
    ]


def test_build_silver_skips_gate_when_disabled() -> None:
    bad = [{"buy_price": 5.1}]

    with pytest.raises(TransformError):
        _ = build_silver(bad, reference_date=REF, run_gate=False)


def test_silver_round_trip_on_disk(tmp_path: Path) -> None:
    silver, _ = build_silver(_raw_ok(), reference_date=REF)
    destination = write_silver(silver, tmp_path / "silver.csv")

    read_back = read_bronze_csv(destination)
    assert read_back[0]["quote_date"] == "2026-06-05"
    assert read_back[1]["sell_rate"] == "5.22"
