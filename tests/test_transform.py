from __future__ import annotations

from collections.abc import Mapping
from datetime import date

import pytest

from ptax_pipeline.ingestion import RawRecord, extract_records
from ptax_pipeline.transform import (
    SILVER_FIELDS,
    TransformError,
    parse_decimal,
    parse_quote_date,
    transform_record,
    transform_records,
)


@pytest.mark.parametrize(
    "value, expected",
    [
        (5.11, 5.11),
        (5, 5.0),
        ("5.11", 5.11),
        ("  5 ", 5.0),
        ("0", 0.0),
    ],
)
def test_parse_decimal_accepts_valid_cases(value: object, expected: float) -> None:
    assert parse_decimal(value) == pytest.approx(expected)


@pytest.mark.parametrize(
    "invalid_value",
    [None, "", "5.33.52", "0,,0,0.0", ""],
)
def test_parse_decimal_rejects_invalid_formats(invalid_value: object) -> None:
    with pytest.raises(TransformError):
        _ = parse_decimal(invalid_value)


@pytest.mark.parametrize(
    "value, expected",
    [
        ("2026-01-01", date(2026, 1, 1)),
        ("2026-01-02T00:00:00", date(2026, 1, 2)),
        ("2026-01-02T00:00:00Z", date(2026, 1, 2)),
    ],
)
def test_parse_quote_date_valid_cases(value: str, expected: date) -> None:
    assert parse_quote_date(value) == expected


@pytest.mark.parametrize(
    "invalid_value",
    [None, "", "2-026-01-01T00:00:00", ".2026-01-0..2T.00:00:00Z", "20-26-01-02T00:00:00+00:00"],
)
def test_parse_quote_date_rejects_invalid_formats(invalid_value: object) -> None:
    with pytest.raises(TransformError):
        _ = parse_quote_date(invalid_value)


def test_transform_record_happy_path(raw_record: RawRecord) -> None:
    result = transform_record(raw_record)

    assert set(result) == set(SILVER_FIELDS)
    assert result["quote_date"] == date(2022, 1, 1)
    assert result["buy_rate"] == pytest.approx(5.10)
    assert result["sell_rate"] == pytest.approx(5.12)


def test_transform_record_computes_spread(raw_record: RawRecord) -> None:
    result = transform_record(raw_record)

    assert result["spread"] == pytest.approx(0.02)
    assert result["spread"] > 0


def test_transform_records_accepts_csv_data(raw_record_csv: dict[str, str]) -> None:
    result = transform_record(raw_record_csv)

    assert result["buy_rate"] == pytest.approx(5.10)
    assert result["quote_date"] == date(2022, 1, 1)


def test_transform_records_identifies_failing_rows(raw_record: RawRecord) -> None:
    batch: list[Mapping[str, object]] = [raw_record, {"buy_price": 5.11}]

    with pytest.raises(TransformError):
        _ = transform_records(batch)


def test_transform_records_preserves_order_and_size(api_payload_sample: dict[str, object]) -> None:
    result = transform_records(extract_records(api_payload_sample))
    assert result[0]["quote_date"] == date(2022, 1, 1)
    assert result[1]["quote_date"] == date(2022, 2, 1)
