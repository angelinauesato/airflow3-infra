from __future__ import annotations

import json
import statistics
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .quality.criticality import Severity, ValidationReport


@dataclass
class Alert:
    severity: Severity
    check_name: str
    message: str

    @property
    def blocking(self):
        return self.severity == Severity.BLOCKER


def build_alerts(report: ValidationReport) -> list[Alert]:
    return [
        Alert(
            severity=r.severity,
            check_name=r.name,
            message=f"{r.name} failed (observed={r.observed!r}; expected={r.condition})",
        )
        for r in report.failures
    ]


def route_alerts(alerts: list[Alert]) -> dict[str, list[Alert]]:
    return {
        "blocking": [a for a in alerts if a.blocking],
        "notifying": [a for a in alerts if not a.blocking],
    }


def console_alerter(alerts: list[Alert]) -> None:
    routes = route_alerts(alerts)
    for alert in routes["blocking"]:
        print(f"BLOCKING ALERT: {alert.message}")
    for alert in routes["notifying"]:
        print(f"NOTIFYING ALERT: {alert.message}")


def emit_alerts(
    report: ValidationReport,
    *,
    channel: Callable[[list[Alert]], None] = console_alerter,
) -> list[Alert]:
    alerts = build_alerts(report)
    if alerts:
        channel(alerts)
    return alerts


def record_run(
    report: ValidationReport,
    *,
    path: Path,
    run_id: str,
    when: datetime | None = None,
    extra_metrics: dict[str, object] | None = None,
) -> dict[str, object]:
    when = when or datetime.now(UTC)
    record = {
        "run_id": run_id,
        "timestamp": when.isoformat(),
        "passed_gates": report.passed_gate,
        "success_rate": round(report.success_rate, 4),
        "blocking_failures": len(report.blocking_failures),
        "warnings": len(report.warnings),
        "checks": [
            {
                "name": r.name,
                "success": r.success,
                "severity": r.severity.value,
            }
            for r in report.results
        ],
    }
    if extra_metrics:
        record["metrics"] = extra_metrics

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def read_history(path: Path) -> list[dict[str, object]]:
    path = Path(path)
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


@dataclass
class DriftResult:
    is_anomaly: bool
    value: float
    mean: float | None
    stddev: float | None
    z_score: float | None


def detect_drift(
    history_values: list[float],
    current_value: float,
    *,
    z_threshold: float = 3.0,
    min_history: int = 5,
) -> DriftResult:
    if len(history_values) < min_history:
        return DriftResult(False, current_value, None, None, None)

    mean = statistics.fmean(history_values)
    stddev = statistics.pstdev(history_values)
    if stddev == 0:
        is_anomaly = current_value != mean
        z = float("inf") if is_anomaly else 0.0
        return DriftResult(is_anomaly, current_value, mean, 0.0, z)

    z = (current_value - mean) / stddev
    return DriftResult(abs(z) > z_threshold, current_value, mean, stddev, z)
