from __future__ import annotations

from datetime import date

import pytest

pytest.importorskip("great_expectations", minversion="1.0")
import pandas as pd

from ptax_pipeline.quality.criticality import (
    CriticalityQualityError,
    Severity,
)
from ptax_pipeline.quality.expectations import (
    run_quality_gate,
    validate_silver,
)


def _good_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "quote_date": date(2026, 1, 1),
                "buy_rate": 5.1,
                "sell_rate": 5.11,
                "spread": 0.01,
            },
            {
                "quote_date": date(2026, 1, 2),
                "buy_rate": 5.2,
                "sell_rate": 5.22,
                "spread": 0.02,
            },
            {
                "quote_date": date(2026, 1, 3),
                "buy_rate": 5.3,
                "sell_rate": 5.33,
                "spread": 0.03,
            },
        ]
    )


def test_good_data_passes_gate() -> None:
    report = run_quality_gate(_good_df())
    assert report.passed_gate
    assert report.success_rate == 1.0


def test_null_in_critical_column_fails_gate() -> None:
    df = _good_df()
    df.loc[0, "buy_rate"] = None
    with pytest.raises(CriticalityQualityError):
        run_quality_gate(df)


def test_duplicate_date_fails_uniqueness_gate() -> None:
    df = _good_df()
    df.loc[1, "quote_date"] = date(2026, 1, 1)
    with pytest.raises(CriticalityQualityError):
        run_quality_gate(df)


def test_sell_lower_than_buy_fails_relationship() -> None:
    df = _good_df()
    df.loc[0, "sell_rate"] = 4.9
    with pytest.raises(CriticalityQualityError):
        run_quality_gate(df)


def test_range_outlier_is_only_warning() -> None:
    df = _good_df()
    df.loc[0, "buy_rate"] = 99.0
    df.loc[0, "sell_rate"] = 99.1
    df.loc[0, "spread"] = 0.11

    report = validate_silver(df)
    assert report.passed_gate
    assert any(not r.success and r.severity is Severity.WARNING for r in report.results)
