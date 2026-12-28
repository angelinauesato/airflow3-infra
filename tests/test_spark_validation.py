from __future__ import annotations

from collections.abc import Iterator
from datetime import date

import pytest

pytest.importorskip("pyspark")

from pyspark.sql import SparkSession

from ptax_pipeline.quality.criticality import CriticalityQualityError
from ptax_pipeline.quality.spark_validation import (
    run_spark_gate,
    validate_spark,
)


@pytest.fixture(scope="module")
def spark() -> Iterator[SparkSession]:
    session = (
        SparkSession.builder.appName("test-spark-validation")
        .master("local")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    yield session
    session.stop()


def _good_rows() -> list[tuple[date, float, float, float]]:
    return [
        (date(2026, 1, 1), 5.0, 5.05, 0.05),
        (date(2026, 1, 2), 5.10, 5.11, 0.01),
        (date(2026, 1, 3), 5.12, 5.13, 0.02),
    ]


COLUMNS: list[str] = ["quote_date", "buy_rate", "sell_rate", "spread"]


def test_spark_good_data_passes(spark: SparkSession) -> None:
    sdf = spark.createDataFrame(_good_rows(), COLUMNS)
    report = run_spark_gate(sdf)
    assert report.passed_gate


def test_spark_detects_duplicates(spark: SparkSession) -> None:
    rows = _good_rows() + [(date(2026, 1, 1), 5.0, 5.05, 0.05)]
    sdf = spark.createDataFrame(rows, COLUMNS)
    with pytest.raises(CriticalityQualityError):
        run_spark_gate(sdf)


def test_spark_detects_sell_lower_than_buy(spark: SparkSession) -> None:
    rows = _good_rows() + [(date(2026, 1, 5), 5.0, 4.95, 0.05)]
    sdf = spark.createDataFrame(rows, COLUMNS)
    report = validate_spark(sdf)
    assert not report.passed_gate
    assert any(
        "relationship(buy_rate <= sell_rate)" in r.name and not r.success for r in report.results
    )


def test_spark_outlier_is_only_a_warning(spark: SparkSession) -> None:
    rows = _good_rows() + [(date(2026, 1, 5), 110.0, 111.0, 1.0)]
    sdf = spark.createDataFrame(rows, COLUMNS)
    report = validate_spark(sdf)
    assert report.passed_gate
    assert len(report.warnings) >= 1
