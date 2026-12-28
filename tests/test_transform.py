from __future__ import annotations

from collections.abc import Mapping
from datetime import date

import pytest

from ptax_pipeline.ingestion import RawRecord, extract_records
from ptax_pipeline.transform import (
    SILVER_FIELDS,
    TransformError,
    parse_date,
    parse_decimal,
    transform_record,
    transform_records,
)


# --------------------------------------------------------------------------- #
# parse_decimal
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "value, expected",
    [
        (5.11, 5.11),
        (5, 5.0),
        ("5.11", 5.11),
        ("  5 ", 5.0),
        ("0", 0.0),
        ("5,12", 5.12),  # comma decimal separator is normalized to a dot
        (" 5,10 ", 5.1),
        ("-1.5", -1.5),
    ],
)
def test_parse_decimal_accepts_valid_cases(value: object, expected: float) -> None:
    assert parse_decimal(value) == pytest.approx(expected)


@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        True,
        False,
        "",
        "   ",
        "abc",
        "5.33.52",
        "0,,0,0.0",
        [],
        {"value": 1},
        1j,
    ],
)
def test_parse_decimal_rejects_invalid_formats(invalid_value: object) -> None:
    with pytest.raises(TransformError):
        _ = parse_decimal(invalid_value)


def test_parse_decimal_bool_raises_specific_message() -> None:
    with pytest.raises(TransformError, match="bool"):
        _ = parse_decimal(True)


def test_parse_decimal_none_raises_specific_message() -> None:
    with pytest.raises(TransformError, match="None"):
        _ = parse_decimal(None)


def test_parse_decimal_unsupported_type_message() -> None:
    with pytest.raises(TransformError, match="not a string or number"):
        _ = parse_decimal(object())


# --------------------------------------------------------------------------- #
# parse_date
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "value, expected",
    [
        ("2026-01-01", date(2026, 1, 1)),
        (" 2026-01-01 ", date(2026, 1, 1)),
        ("2026-01-02T00:00:00", date(2026, 1, 2)),
        ("2026-01-02T00:00:00Z", date(2026, 1, 2)),
        ("2026-01-02T00:00:00.123456+00:00", date(2026, 1, 2)),
        ("2026-01-02 10:30:00", date(2026, 1, 2)),
        ("2022-02-01T00:00:00", date(2022, 2, 1)),
    ],
)
def test_parse_date_valid_cases(value: str, expected: date) -> None:
    assert parse_date(value) == expected


@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        20260101,
        "",
        "   ",
        "2-026-01-01T00:00:00",
        ".2026-01-0..2T.00:00:00Z",
        "20-26-01-02T00:00:00+00:00",
        "2026-13-01",
        "2026-01-32",
        "01/02/2026",
    ],
)
def test_parse_date_rejects_invalid_formats(invalid_value: object) -> None:
    with pytest.raises(TransformError):
        _ = parse_date(invalid_value)


def test_parse_date_non_string_message() -> None:
    with pytest.raises(TransformError, match="not a string"):
        _ = parse_date(20260101)


def test_parse_date_empty_message() -> None:
    with pytest.raises(TransformError, match="empty"):
        _ = parse_date("   ")


# --------------------------------------------------------------------------- #
# transform_record
# --------------------------------------------------------------------------- #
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


def test_transform_record_accepts_csv_strings(raw_record_csv: dict[str, str]) -> None:
    result = transform_record(raw_record_csv)

    assert result["buy_rate"] == pytest.approx(5.10)
    assert result["sell_rate"] == pytest.approx(5.12)
    assert result["quote_date"] == date(2022, 1, 1)
    assert result["spread"] == pytest.approx(0.02)


def test_transform_record_rounds_spread_to_six_decimals() -> None:
    raw: Mapping[str, object] = {
        "buy_price": "5.1000001",
        "sell_price": "5.1000009",
        "quote_datetime": "2022-01-01T00:00:00",
    }

    result = transform_record(raw)

    assert result["spread"] == 0.000001
    assert result["spread"] == round(5.1000009 - 5.1000001, 6)


def test_transform_record_accepts_zero_spread() -> None:
    raw: Mapping[str, object] = {
        "buy_price": 5.10,
        "sell_price": 5.10,
        "quote_datetime": "2022-01-01T00:00:00",
    }

    result = transform_record(raw)

    assert result["spread"] == 0.0


def test_transform_record_rejects_sell_below_buy() -> None:
    raw: Mapping[str, object] = {
        "buy_price": 5.20,
        "sell_price": 5.10,
        "quote_datetime": "2022-01-01T00:00:00",
    }

    with pytest.raises(TransformError, match="Sell rate is less than buy rate"):
        _ = transform_record(raw)


def test_transform_record_missing_fields_are_rejected() -> None:
    with pytest.raises(TransformError):
        _ = transform_record({"buy_price": 5.11})


# --------------------------------------------------------------------------- #
# transform_records
# --------------------------------------------------------------------------- #
def test_transform_records_preserves_order_and_size(api_payload_sample: dict[str, object]) -> None:
    raw_records = extract_records(api_payload_sample)

    result = transform_records(raw_records)

    assert len(result) == len(raw_records) == 2
    assert result[0]["quote_date"] == date(2022, 1, 1)
    assert result[1]["quote_date"] == date(2022, 2, 1)
    assert result[0]["sell_rate"] == pytest.approx(5.12)
    assert result[1]["buy_rate"] == pytest.approx(5.11)


def test_transform_records_empty_sequence_returns_empty_list() -> None:
    assert transform_records([]) == []


def test_transform_records_identifies_failing_rows(raw_record: RawRecord) -> None:
    batch: list[Mapping[str, object]] = [raw_record, {"buy_price": 5.11}]

    with pytest.raises(TransformError, match="Record 1 is invalid"):
        _ = transform_records(batch)


def test_transform_records_propagates_cause(raw_record: RawRecord) -> None:
    batch: list[Mapping[str, object]] = [raw_record, {"buy_price": 5.20, "sell_price": 5.10,
                                                      "quote_datetime": "2022-01-01T00:00:00"}]

    with pytest.raises(TransformError, match="Record 1 is invalid") as excinfo:
        _ = transform_records(batch)

    assert isinstance(excinfo.value.__cause__, TransformError)
    assert "Sell rate is less than buy rate" in str(excinfo.value.__cause__)
