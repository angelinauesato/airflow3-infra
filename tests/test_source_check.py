from __future__ import annotations

from datetime import date

from ptax_pipeline.ingestion import RawRecord
from ptax_pipeline.quality.source_check import (
    check_completeness,
    check_schema,
    check_volume,
)

REF = date(2026, 6, 6)


def _good_records() -> list[RawRecord]:
    return [
        {"buy_price": 5.10, "sell_price": 5.11, "quote_datetime": "2026-08-05"},
        {"buy_price": 5.13, "sell_price": 5.15, "quote_datetime": "2026-08-06"},
    ]


def test_schema_ok_when_fields_match() -> None:
    assert check_schema(_good_records()).passed


def test_schema_detects_missing_field() -> None:
    records = [
        {
            "buy_price": 5.10,
            "quote_datetime": "2026-08-05",
        }
    ]
    result = check_schema(records)

    assert not result.passed
    assert "sell_price" in result.details


def test_schema_detects_unexpected_field() -> None:
    records = [dict(_good_records()[0], newField=1)]
    result = check_schema(records)

    assert not result.passed
    assert "newField" in result.details


def test_volume_rejects_empty_load() -> None:
    result = check_volume([], min_rows=1)
    assert not result.passed
    assert result.metric == 0


def test_volume_rejects_partial_load() -> None:
    result = check_volume(_good_records(), min_rows=10)
    assert not result.passed


def test_completeness_detects_empty_cell() -> None:
    records = [{"buy_price": 5.10, "sell_price": None, "quote_datetime": ""}]
    result = check_completeness(records)

    assert not result.passed
    assert result.metric == 2
