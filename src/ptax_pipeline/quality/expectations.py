from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pandas as pd

from .criticality import (
    ExpectationResult,
    Severity,
    ValidationReport,
    enforce_gate,
)

if TYPE_CHECKING:
    from great_expectations.core.expectation_suite import ExpectationSuite
    from great_expectations.data_context import AbstractDataContext
    from great_expectations.expectations.expectation import Expectation
    from great_expectations.expectations.expectation_config import (
        ExpectationConfiguration,
    )

os.environ.setdefault("GX_ANALYTICS_ENABLED", "false")

SUITE_NAME = "ptax_silver_suite"

SPREAD_MAX = 0.1


def _argument(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["quote_date"] = pd.to_datetime(df["quote_date"])
    df["weekday"] = df["quote_date"].dt.weekday
    return df


def _blocker() -> dict[str, str]:
    return {"severity": Severity.BLOCKER.value}


def _warning() -> dict[str, str]:
    return {"severity": Severity.WARNING.value}


def build_expectations() -> list[Expectation]:
    from great_expectations import expectations as gx

    expectations: list[Expectation] = []

    expectations.append(
        gx.ExpectTableColumnsToMatchSet(
            column_set=["quote_date", "buy_rate", "sell_rate", "spread", "weekday"],
            meta=_blocker(),
        )
    )
    for column in ["quote_date", "buy_rate", "sell_rate"]:
        expectations.append(
            gx.ExpectColumnValuesToNotBeNull(
                column=column,
                meta=_blocker(),
            )
        )

    expectations.append(
        gx.ExpectColumnValuesToBeUnique(
            column="quote_date",
            meta=_blocker(),
        )
    )

    expectations.append(
        gx.ExpectColumnPairValuesAToBeGreaterThanB(
            column_B="buy_rate",
            column_A="sell_rate",
            or_equal=True,
            meta=_blocker(),
        )
    )

    expectations.append(
        gx.ExpectColumnValuesToBeBetween(
            column="spread",
            min_value=0,
            max_value=SPREAD_MAX,
            meta=_warning(),
        )
    )

    return expectations


def build_suite(context: AbstractDataContext) -> ExpectationSuite:
    import great_expectations as gx

    return context.suites.add(
        gx.ExpectationSuite(name=SUITE_NAME, expectations=build_expectations())
    )


def _severity_of(expectation_config: ExpectationConfiguration) -> Severity:
    meta = expectation_config.meta or {}
    value = meta.get("severity", Severity.WARNING.value)

    try:
        return Severity(value)
    except ValueError as error:
        raise ValueError(f"Invalid severity value: {value}") from error


def validate_silver(df: pd.DataFrame) -> ValidationReport:
    import great_expectations as gx

    df = _argument(df)

    context = gx.get_context(mode="ephemeral")
    data_source = context.data_sources.add_pandas(name="ptax")
    asset = data_source.add_dataframe_asset(name="silver")
    batch_definition = asset.add_batch_definition_whole_dataframe("single_batch")

    suite = build_suite(context)
    batch = batch_definition.get_batch(batch_parameters={"dataframe": df})
    gx_result = batch.validate(suite)

    results: list[ExpectationResult] = []
    for item in gx_result.results:
        config = item.expectation_config
        kwargs = getattr(config, "kwargs", {}) or {}
        name = getattr(config, "type", "expectation")
        column = kwargs.get("column") or kwargs.get("column_A") or ""
        results.append(
            ExpectationResult(
                name=f"{name}({column})" if column else name,
                success=bool(item.success),
                severity=_severity_of(config),
                observed=getattr(item, "result", {}),
                condition=str(kwargs),
            )
        )
    return ValidationReport(results)


def run_quality_gate(df: pd.DataFrame) -> ValidationReport:
    return enforce_gate(validate_silver(df))


__all__ = [
    "SUITE_NAME",
    "build_suite",
    "validate_silver",
    "run_quality_gate",
]
