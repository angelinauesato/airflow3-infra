from __future__ import annotations

from datetime import date

import pytest

from ptax_pipeline.ingestion import RawRecord
from ptax_pipeline.quality import (
    CheckResult,
    GateReport,
    QualityGateError,
    check_completeness,
    check_freshness,
    check_schema,
    check_volume,
    run_source_gate,
)

REF = date(2026, 6, 6)


def _good_records() -> list[RawRecord]:
    return [
        {"buy_price": 5.10, "sell_price": 5.11, "quote_datetime": "2026-06-05"},
        {"buy_price": 5.13, "sell_price": 5.15, "quote_datetime": "2026-06-06T10:00:00"},
    ]


# --------------------------------------------------------------------------- #
# CheckResult
# --------------------------------------------------------------------------- #
def test_check_result_str_with_details() -> None:
    result = CheckResult(name="volume", passed=True, metric=12, condition="rows >= 1",
                         details="12 rows loaded")

    assert str(result) == "[PASSED] volume: metric=12 | condition=rows >= 1 | 12 rows loaded"


def test_check_result_str_without_details() -> None:
    result = CheckResult(name="volume", passed=False, metric=0, condition="rows >= 1")

    assert str(result) == "[FAILED] volume: metric=0 | condition=rows >= 1"


# --------------------------------------------------------------------------- #
# check_schema
# --------------------------------------------------------------------------- #
def test_schema_ok_when_fields_match() -> None:
    result = check_schema(_good_records())

    assert result.passed
    assert result.name == "schema_drift"
    assert result.details == ""
    assert result.metric == ["buy_price", "quote_datetime", "sell_price"]


def test_schema_detects_missing_field() -> None:
    records = [{"buy_price": 5.10, "quote_datetime": "2026-08-05"}]
    result = check_schema(records)

    assert not result.passed
    assert "sell_price" in result.details
    assert "missing fields" in result.details


def test_schema_detects_unexpected_field() -> None:
    records = [dict(_good_records()[0], newField=1)]
    result = check_schema(records)

    assert not result.passed
    assert "newField" in result.details
    assert "unexpected fields" in result.details


def test_schema_detects_both_missing_and_unexpected() -> None:
    records = [{"buy_price": 5.10, "quote_datetime": "2026-08-05", "extra": 1}]
    result = check_schema(records)

    assert not result.passed
    assert "missing fields" in result.details
    assert "unexpected fields" in result.details


def test_schema_considers_fields_from_every_record() -> None:
    records: list[dict[str, object]] = [
        {"buy_price": 5.10, "sell_price": 5.11, "quote_datetime": "2026-06-05"},
        {"buy_price": 5.12, "sell_price": 5.13},
    ]

    assert check_schema(records).passed
    assert not check_completeness(records).passed


def test_schema_fails_on_empty_records() -> None:
    result = check_schema([])

    assert not result.passed
    assert result.details == "no records to inspect"


# --------------------------------------------------------------------------- #
# check_volume
# --------------------------------------------------------------------------- #
def test_volume_passes_at_boundary() -> None:
    result = check_volume(_good_records(), min_rows=2)

    assert result.passed
    assert result.metric == 2
    assert result.condition == "rows >= 2"


def test_volume_rejects_empty_load() -> None:
    result = check_volume([], min_rows=1)

    assert not result.passed
    assert result.metric == 0
    assert result.condition == "rows >= 1"


def test_volume_rejects_partial_load() -> None:
    result = check_volume(_good_records(), min_rows=10)

    assert not result.passed
    assert result.metric == 2
    assert "10" in result.details


# --------------------------------------------------------------------------- #
# check_completeness
# --------------------------------------------------------------------------- #
def test_completeness_passes_when_all_fields_filled() -> None:
    result = check_completeness(_good_records())

    assert result.passed
    assert result.metric == 0
    assert result.details == ""


def test_completeness_detects_empty_cell() -> None:
    records = [{"buy_price": 5.10, "sell_price": None, "quote_datetime": ""}]
    result = check_completeness(records)

    assert not result.passed
    assert result.metric == 2
    assert "examples" in result.details


def test_completeness_counts_whitespace_and_missing_keys() -> None:
    records = [
        {"buy_price": 5.10, "sell_price": "   ", "quote_datetime": "2026-06-05"},
        {"buy_price": 5.12, "quote_datetime": "2026-06-06"},
    ]
    result = check_completeness(records)

    assert not result.passed
    assert result.metric == 2


def test_completeness_accepts_zero_and_false_values() -> None:
    records = [{"buy_price": 0, "sell_price": 0.0, "quote_datetime": "2026-06-05"}]

    assert check_completeness(records).passed


def test_completeness_limits_examples_to_three() -> None:
    records = [
        {"buy_price": None, "sell_price": None, "quote_datetime": None},
        {"buy_price": None, "sell_price": None, "quote_datetime": None},
    ]
    result = check_completeness(records)

    assert result.metric == 6
    assert result.details.count("=None") == 3


# --------------------------------------------------------------------------- #
# check_freshness
# --------------------------------------------------------------------------- #
def test_freshness_passes_for_fresh_records() -> None:
    result = check_freshness(_good_records(), reference_date=REF, max_age_days=7)

    assert result.passed
    assert result.metric == 0
    assert "most recent record: #1" in result.details
    assert "2026-06-06" in result.details


def test_freshness_passes_at_exact_max_age() -> None:
    records = [{"quote_datetime": "2026-05-30"}]

    result = check_freshness(records, reference_date=REF, max_age_days=7)

    assert result.passed
    assert result.metric == 7


def test_freshness_fails_when_stale() -> None:
    records = [{"quote_datetime": "2026-05-01"}]

    result = check_freshness(records, reference_date=REF, max_age_days=7)

    assert not result.passed
    assert result.metric == 36
    assert "age: 36 days" in result.details


def test_freshness_uses_the_most_recent_record() -> None:
    records = [
        {"quote_datetime": "2026-05-01"},
        {"quote_datetime": "2026-06-05"},
        {"quote_datetime": "2026-04-01"},
    ]

    result = check_freshness(records, reference_date=REF, max_age_days=7)

    assert result.passed
    assert result.metric == 1
    assert "record" in result.details


def test_freshness_fails_on_unparsable_date() -> None:
    records = [{"quote_datetime": "not-a-date"}]

    result = check_freshness(records, reference_date=REF)

    assert not result.passed
    assert result.metric is None
    assert "failed to parse dates" in result.details
    assert "record 0" in result.details


def test_freshness_fails_on_empty_records() -> None:
    result = check_freshness([], reference_date=REF)

    assert not result.passed
    assert result.details == "no records to inspect"


def test_freshness_defaults_to_today() -> None:
    records = [{"quote_datetime": date.today().isoformat()}]

    result = check_freshness(records)

    assert result.passed
    assert result.metric == 0


# --------------------------------------------------------------------------- #
# GateReport / run_source_gate
# --------------------------------------------------------------------------- #
def test_gate_report_passed_and_failed_properties() -> None:
    ok = CheckResult(name="a", passed=True, metric=1, condition="x")
    bad = CheckResult(name="b", passed=False, metric=0, condition="y")

    report = GateReport(results=[ok, bad])

    assert not report.passed
    assert report.failed == [bad]
    assert GateReport().passed


def test_run_source_gate_passes_and_returns_four_checks() -> None:
    report = run_source_gate(_good_records(), reference_date=REF)

    assert report.passed
    assert report.failed == []
    assert [r.name for r in report.results] == [
        "schema_drift",
        "volume",
        "completeness",
        "freshness",
    ]


def test_run_source_gate_raises_on_failure() -> None:
    with pytest.raises(QualityGateError) as excinfo:
        run_source_gate([{"buy_price": 5.1}], reference_date=REF)

    error = excinfo.value
    names = {failure.name for failure in error.failures}
    assert {"schema_drift", "completeness"} <= names
    assert "volume" not in names  # one record still satisfies volume >= 1
    assert "[FAILED]" in str(error)


def test_run_source_gate_can_return_failures_without_raising() -> None:
    report = run_source_gate([{"buy_price": 5.1}], reference_date=REF, raise_on_failure=False)

    assert not report.passed
    assert [failure.name for failure in report.failed] == [
        "schema_drift",
        "completeness",
        "freshness",
    ]
    assert len(report.results) == 4


def test_run_source_gate_flags_stale_data() -> None:
    records = [
        {
            "buy_price": 5.10,
            "sell_price": 5.11,
            "quote_datetime": "2025-01-01T00:00:00",
        }
    ]

    with pytest.raises(QualityGateError) as excinfo:
        run_source_gate(records, reference_date=REF)

    failed = excinfo.value.failures
    assert [f.name for f in failed] == ["freshness"]
    assert failed[0].metric == (REF - date(2025, 1, 1)).days


def test_run_source_gate_flags_empty_load() -> None:
    with pytest.raises(QualityGateError) as excinfo:
        run_source_gate([], reference_date=REF)

    assert [f.name for f in excinfo.value.failures] == [
        "schema_drift",
        "volume",
        "freshness",
    ]
