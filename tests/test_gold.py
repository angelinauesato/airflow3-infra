from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from ptax_pipeline.gold import (
    GOLD_FIELDS,
    build_gold,
    silver_to_frame,
    write_gold,
)


def _silver_records() -> list[dict[str, object]]:
    return [
        {"quote_date": date(2026, 1, 1), "buy_rate": 5.0, "sell_rate": 5.1, "spread": 0.1},
        {"quote_date": date(2026, 1, 2), "buy_rate": 5.2, "sell_rate": 5.3, "spread": 0.1},
        {"quote_date": date(2026, 2, 1), "buy_rate": 5.4, "sell_rate": 5.5, "spread": 0.1},
    ]


def test_build_gold_aggregates_records_by_month() -> None:
    result = build_gold(_silver_records())

    assert result == [
        {
            "year_month": "2026-01",
            "buy_rate_avg": 5.1,
            "sell_rate_avg": 5.2,
            "spread_avg": 0.1,
            "sell_rate_min": 5.1,
            "sell_rate_max": 5.3,
            "bulletin_count": 2,
        },
        {
            "year_month": "2026-02",
            "buy_rate_avg": 5.4,
            "sell_rate_avg": 5.5,
            "spread_avg": 0.1,
            "sell_rate_min": 5.5,
            "sell_rate_max": 5.5,
            "bulletin_count": 1,
        },
    ]


def test_build_gold_returns_empty_for_no_records() -> None:
    assert build_gold([]) == []
    assert silver_to_frame([]).empty


def test_write_gold_uses_expected_columns(tmp_path: Path) -> None:
    destination = write_gold(build_gold(_silver_records()), tmp_path / "gold.csv")

    assert destination.exists()
    assert list(pd.read_csv(destination).columns) == list(GOLD_FIELDS)
