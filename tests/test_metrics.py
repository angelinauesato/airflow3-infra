from __future__ import annotations

from datetime import date

from ptax_pipeline.metrics import (
    build_drift_metrics,
    detect_sell_rate_drift,
    summarize_silver,
)


def _silver_records() -> list[dict[str, object]]:
    return [
        {"quote_date": date(2026, 6, 5), "sell_rate": 5.10},
        {"quote_date": date(2026, 6, 6), "sell_rate": 5.20},
    ]


def test_silver_summary_reports_count_average_and_freshness() -> None:
    metrics = summarize_silver(_silver_records(), reference_date=date(2026, 6, 8))

    assert metrics == {
        "silver_record_count": 2,
        "sell_rate_avg": 5.15,
        "latest_quote_age_days": 2,
    }


def test_empty_silver_summary_reports_missing_measurements() -> None:
    assert summarize_silver([], reference_date=date(2026, 6, 8)) == {
        "silver_record_count": 0,
        "sell_rate_avg": None,
        "latest_quote_age_days": None,
    }


def test_detect_sell_rate_drift_returns_none_without_numeric_current_average() -> None:
    history = [{"metrics": {"sell_rate_avg": value}} for value in (4.90, 4.91, 4.92, 4.93, 4.94)]

    assert detect_sell_rate_drift(history, {}) is None
    assert detect_sell_rate_drift(history, {"sell_rate_avg": None}) is None
    assert detect_sell_rate_drift(history, {"sell_rate_avg": "not-a-number"}) is None
    assert detect_sell_rate_drift(history, {"sell_rate_avg": True}) is None


def test_detect_sell_rate_drift_skips_history_entries_without_metrics() -> None:
    history: list[dict[str, object]] = [
        {"metrics": None},
        {"other": 1},
        {"metrics": {"sell_rate_avg": "not-a-number"}},
        {"metrics": {"sell_rate_avg": 4.90}},
        {"metrics": {"sell_rate_avg": 4.92}},
        {"metrics": {"sell_rate_avg": 4.94}},
        {"metrics": {"sell_rate_avg": 4.96}},
        {"metrics": {"sell_rate_avg": 4.98}},
    ]

    drift = detect_sell_rate_drift(history, {"sell_rate_avg": 5.0})

    assert drift is not None
    assert drift.mean is not None
    assert 4.90 < drift.mean < 5.0
    assert not drift.is_anomaly


def test_build_drift_metrics_without_drift_reports_no_anomaly() -> None:
    assert build_drift_metrics(None) == {
        "sell_rate_drift_anomaly": False,
        "sell_rate_drift_z_score": None,
    }
