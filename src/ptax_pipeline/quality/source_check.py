from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

from ..config import EXPECTED_FIELDS, FRESHNESS_SLA_DAYS, MIN_EXPECTED_ROWS
from ..transform import TransformError, parse_quote_date


@dataclass
class CheckResult:
    name: str
    passed: bool
    metric: object
    condition: str
    details: str = ""

    def __str__(self) -> str:
        status = "PASSED" if self.passed else "FAILED"
        base = f"[{status}] {self.name}: metric={self.metric} | condition={self.condition}"

        return f"{base} | {self.details}" if self.details else base


def check_schema(
    records: Sequence[Mapping[str, object]], expected_fields: tuple[str, ...] = EXPECTED_FIELDS
) -> CheckResult:
    if not records:
        return CheckResult(
            name="schema_drift",
            passed=True,
            metric=set(),
            condition=f"fields == {set(expected_fields)}",
        )

    present_fields = set(records[0])
    expected = set(expected_fields)
    missing = expected - present_fields
    unexpected = present_fields - expected
    ok = not missing and not unexpected

    details = ""
    if not ok:
        parts = []
        if missing:
            parts.append(f"missing fields: {missing}")
        if unexpected:
            parts.append(f"unexpected fields: {unexpected}")
        details = "; ".join(parts)

    return CheckResult(
        name="schema_drift",
        passed=ok,
        metric=sorted(present_fields),
        condition=f"fields == {expected}",
        details=details,
    )


def check_volume(
    records: Sequence[Mapping[str, object]], min_rows: int = MIN_EXPECTED_ROWS
) -> CheckResult:
    count = len(records)
    return CheckResult(
        name="volume",
        passed=count >= min_rows,
        metric=count,
        condition=f">= {min_rows}",
        details=f"expected at least {min_rows} rows",
    )


def check_completeness(
    records: Sequence[Mapping[str, object]], required_fields: tuple[str, ...] = EXPECTED_FIELDS
) -> CheckResult:
    empty = 0
    examples: list[str] = []
    for index, record in enumerate(records):
        for required_field in required_fields:
            value = record.get(required_field)
            if value is None or (isinstance(value, str) and not value.strip()):
                empty += 1
                if len(examples) < 3:
                    examples.append(f"{index}: {required_field}={value}")

    return CheckResult(
        name="completeness",
        passed=empty == 0,
        metric=empty,
        condition="empty_cells == 0",
        details="" if empty == 0 else f"empty cells: {empty}; examples: {', '.join(examples)}",
    )


def check_freshness(
    records: Sequence[Mapping[str, object]],
    *,
    max_age_days: int = FRESHNESS_SLA_DAYS,
    reference_date: date | None = None,
) -> CheckResult:
    today = reference_date or date.today()

    if not records:
        return CheckResult(
            name="freshness",
            passed=True,
            metric=None,
            condition=f"max_age_days <= {max_age_days}",
            details=f"no records found; max age: {max_age_days} days",
        )

    try:
        dates = [parse_quote_date(r.get("quote_datetime")) for r in records]
    except TransformError as e:
        return CheckResult(
            name="freshness",
            passed=False,
            metric=None,
            condition=f"max_age_days <= {max_age_days}",
            details=f"failed to parse dates: {e}",
        )
    most_recent = max(dates)
    age = (today - most_recent).days
    return CheckResult(
        name="freshness",
        passed=age <= max_age_days,
        metric=age,
        condition=f"max_age_days <= {max_age_days}",
        details=f"most recent record: {most_recent}; age: {age} days",
    )


class QualityGateError(RuntimeError):
    def __init__(self, failures: list[CheckResult]):
        self.failures = failures
        message = "\n".join(str(f) for f in failures)
        super().__init__(f"Quality gate failed: {message}")


@dataclass
class GateReport:
    results: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(result.passed for result in self.results)

    @property
    def failed(self) -> list[CheckResult]:
        return [result for result in self.results if not result.passed]


def run_source_gate(
    records: Sequence[Mapping[str, object]],
    *,
    reference_date: date | None = None,
    raise_on_failure: bool = True,
) -> GateReport:
    report = GateReport(
        results=[
            check_schema(records),
            check_volume(records),
            check_completeness(records),
            check_freshness(records, reference_date=reference_date),
        ]
    )
    if raise_on_failure and not report.passed:
        raise QualityGateError(report.failed)

    return report
