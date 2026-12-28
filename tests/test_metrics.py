from __future__ import annotations

from datetime import date

from ptax_pipeline.metrics import summarize_silver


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
