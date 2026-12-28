from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Severity(StrEnum):
    BLOCKER = "blocker"
    WARNING = "warning"
    INFO = "info"


@dataclass
class ExpectationResult:
    name: str
    success: bool
    severity: Severity
    observed: object = None
    condition: str = ""

    def __str__(self) -> str:
        status = "OK" if self.success else "FAIL"
        return (
            f"[{self.severity.value.upper():7}] {status:6} {self.name}"
            f" | observed: {self.observed!r} | condition: {self.condition}"
        )


@dataclass
class ValidationReport:
    results: list[ExpectationResult] = field(default_factory=list)

    @property
    def failures(self) -> list[ExpectationResult]:
        return [result for result in self.results if not result.success]

    @property
    def blocking_failures(self) -> list[ExpectationResult]:
        return [
            result
            for result in self.results
            if not result.success and result.severity == Severity.BLOCKER
        ]

    @property
    def warnings(self) -> list[ExpectationResult]:
        return [
            result
            for result in self.results
            if not result.success and result.severity == Severity.WARNING
        ]

    @property
    def passed_gate(self) -> bool:
        return len(self.blocking_failures) == 0

    @property
    def success_rate(self) -> float:
        if not self.results:
            return 1.0

        ok = sum(1 for result in self.results if result.success)
        return ok / len(self.results)

    def summary(self) -> str:
        lines = [str(r) for r in self.results]
        lines.append(
            f"-> gate {'PASSED' if self.passed_gate else 'FAILED'}"
            + f" | success rate: {self.success_rate:.2%}"
            + f" | blocking failures: {len(self.blocking_failures)}"
            + f" | warnings: {len(self.warnings)}"
        )
        return "\n".join(lines)


class CriticalityQualityError(RuntimeError):
    def __init__(self, report: ValidationReport):
        self.report: ValidationReport = report
        failures = "\n -".join(str(r) for r in report.blocking_failures)
        super().__init__(f"Quality gate failed: {failures}")


def enforce_gate(report: ValidationReport) -> ValidationReport:
    if not report.passed_gate:
        raise CriticalityQualityError(report)

    return report
