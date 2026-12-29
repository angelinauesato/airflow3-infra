from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

from ..config import EXPECTED_FIELDS, FRESHNESS_SLA_DAYS, MIN_EXPECTED_ROWS
from ..transform import TransformError, parse_date

SCHEMA_CHECK_NAME = "schema_drift"
VOLUME_CHECK_NAME = "volume"
COMPLETENESS_CHECK_NAME = "completeness"
FRESHNESS_CHECK_NAME = "freshness"
DATE_FIELD = "quote_datetime"


@dataclass
class CheckResult:
    """Outcome of a single data-quality check."""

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
    records: Sequence[Mapping[str, object]],
    expected_fields: tuple[str, ...] = EXPECTED_FIELDS,
) -> CheckResult:
    """Compare the fields present in the records with ``expected_fields``.

    Every field seen on any record counts as present, so a field missing from
    one row is caught even when the first row is complete. Fails when the
    records are empty or when there is any missing or unexpected field.
    """
    expected = set(expected_fields)
    condition = f"fields == {sorted(expected)}"

    if not records:
        return CheckResult(
            name=SCHEMA_CHECK_NAME,
            passed=False,
            metric=[],
            condition=condition,
            details="no records to inspect",
        )

    present_fields: set[str] = set()
    for record in records:
        present_fields.update(record)

    missing = sorted(expected - present_fields)
    unexpected = sorted(present_fields - expected)
    ok = not missing and not unexpected

    parts: list[str] = []
    if missing:
        parts.append(f"missing fields: {missing}")
    if unexpected:
        parts.append(f"unexpected fields: {unexpected}")

    return CheckResult(
        name=SCHEMA_CHECK_NAME,
        passed=ok,
        metric=sorted(present_fields),
        condition=condition,
        details="; ".join(parts),
    )


def check_volume(
    records: Sequence[Mapping[str, object]],
    min_rows: int = MIN_EXPECTED_ROWS,
) -> CheckResult:
    """Check that at least ``min_rows`` records were loaded."""
    count = len(records)
    return CheckResult(
        name=VOLUME_CHECK_NAME,
        passed=count >= min_rows,
        metric=count,
        condition=f"rows >= {min_rows}",
        details=f"{count} rows loaded; minimum expected: {min_rows}",
    )


def check_completeness(
    records: Sequence[Mapping[str, object]],
    required_fields: tuple[str, ...] = EXPECTED_FIELDS,
) -> CheckResult:
    """Count empty values per row across ``required_fields``.

    A value is empty when it is ``None`` or a blank/whitespace string. Passes
    only when the total count of empty cells is zero.
    """
    empty = 0
    examples: list[str] = []
    for index, record in enumerate(records):
        for required_field in required_fields:
            value = record.get(required_field)
            if value is None or (isinstance(value, str) and not value.strip()):
                empty += 1
                if len(examples) < 3:
                    examples.append(f"{index}: {required_field}={value!r}")

    return CheckResult(
        name=COMPLETENESS_CHECK_NAME,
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
    date_field: str = DATE_FIELD,
) -> CheckResult:
    """Check the age (in days) of the most recent quote against ``max_age_days``.

    The date of every record's ``quote_datetime`` field is parsed; the newest
    one is compared with ``reference_date`` (today by default). Fails when the
    records are empty, when a date cannot be parsed, or when the newest record
    is older than the allowed age.
    """
    today = reference_date or date.today()
    condition = f"age_days <= {max_age_days}"

    if not records:
        return CheckResult(
            name=FRESHNESS_CHECK_NAME,
            passed=False,
            metric=None,
            condition=condition,
            details="no records to inspect",
        )

    dated: list[tuple[date, int, object]] = []
    for index, record in enumerate(records):
        raw_value = record.get(date_field)
        try:
            dated.append((parse_date(raw_value), index, raw_value))
        except TransformError as error:
            details = (
                f"failed to parse dates: record {index} "
                f"{date_field}={raw_value!r}: {error}"
            )
            return CheckResult(
                name=FRESHNESS_CHECK_NAME,
                passed=False,
                metric=None,
                condition=condition,
                details=details,
            )

    most_recent, index, raw_value = max(dated, key=lambda item: item[0])
    age = (today - most_recent).days
    return CheckResult(
        name=FRESHNESS_CHECK_NAME,
        passed=age <= max_age_days,
        metric=age,
        condition=condition,
        details=(
            f"most recent record: #{index} {date_field}={raw_value!r} -> {most_recent}; "
            f"age: {age} days (max {max_age_days})"
        ),
    )


class QualityGateError(RuntimeError):
    """Raised when the source gate fails and ``raise_on_failure`` is True."""

    def __init__(self, failures: list[CheckResult]):
        self.failures = failures
        message = "\n".join(str(failure) for failure in failures)
        super().__init__(f"Quality gate failed: {message}")


@dataclass
class GateReport:
    """Aggregated result of the source quality gate."""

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
    """Run schema, volume, completeness and freshness checks on raw records.

    Returns a ``GateReport`` with all four results; raises ``QualityGateError``
    carrying the failed checks when ``raise_on_failure`` is True and at least
    one check failed.
    """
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
