from __future__ import annotations

from typing import TYPE_CHECKING

from ..config import USD_BRL_MAX, USD_BRL_MIN
from .criticality import (
    ExpectationResult,
    Severity,
    ValidationReport,
    enforce_gate,
)

if TYPE_CHECKING:
    from pyspark.sql import DataFrame

REQUIRED_COLUMNS = ["quote_date", "buy_rate", "sell_rate", "spread"]


def validate_spark(sdf: DataFrame) -> ValidationReport:
    from pyspark.sql import functions as F

    results: list[ExpectationResult] = []
    total = sdf.count()

    columns = set(sdf.columns)
    missing = set(REQUIRED_COLUMNS) - columns
    results.append(
        ExpectationResult(
            name="schema",
            success=not missing,
            severity=Severity.BLOCKER,
            observed=sorted(columns),
            condition=f"contains {list(REQUIRED_COLUMNS)}",
        )
    )
    if missing:
        return ValidationReport(results)

    for column in ("quote_date", "buy_rate", "sell_rate"):
        nulls = sdf.filter(F.col(column).isNull()).count()
        results.append(
            ExpectationResult(
                name=f"nulls-{column}",
                success=nulls == 0,
                severity=Severity.BLOCKER,
                observed=nulls,
                condition="nulls == 0",
            )
        )

    distinct = sdf.select("quote_date").distinct().count()
    duplicates = total - distinct
    results.append(
        ExpectationResult(
            name="uniqueness(quote_date)",
            success=duplicates == 0,
            severity=Severity.BLOCKER,
            observed=duplicates,
            condition="duplicates == 0",
        )
    )

    violations = sdf.filter(F.col("sell_rate") <= F.col("buy_rate")).count()
    results.append(
        ExpectationResult(
            name="relationship(buy_rate <= sell_rate)",
            success=violations == 0,
            severity=Severity.BLOCKER,
            observed=violations,
            condition="buy_rate <= sell_rate",
        )
    )

    for column in ("buy_rate", "sell_rate"):
        out_of_range = sdf.filter(
            (F.col(column) < USD_BRL_MIN) | (F.col(column) > USD_BRL_MAX)
        ).count()
        results.append(
            ExpectationResult(
                name=f"range({column})",
                success=out_of_range == 0,
                severity=Severity.WARNING,
                observed=out_of_range,
                condition=f"{column} in range({USD_BRL_MIN}, {USD_BRL_MAX})",
            )
        )

    return ValidationReport(results)


def run_spark_gate(sdf: DataFrame) -> ValidationReport:
    return enforce_gate(validate_spark(sdf))
