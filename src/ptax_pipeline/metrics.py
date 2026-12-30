from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path

from .config import USD_BRL_MAX, USD_BRL_MIN
from .observability import Alert, DriftResult, console_alerter, detect_drift, read_history
from .quality.criticality import Severity
from .transform import parse_date, parse_decimal


def summarize_silver(
    records: Sequence[Mapping[str, object]],
    *,
    reference_date: date | None = None,
) -> dict[str, object]:
    """Summarize the Silver data for operators and downstream consumers."""
    if not records:
        return {
            "silver_record_count": 0,
            "sell_rate_avg": None,
            "latest_quote_age_days": None,
        }

    quote_dates = [
        value if isinstance(value := record.get("quote_date"), date) else parse_date(value)
        for record in records
    ]
    sell_rates = [parse_decimal(record.get("sell_rate")) for record in records]
    latest_quote = max(quote_dates)
    today = reference_date or date.today()

    return {
        "silver_record_count": len(records),
        "sell_rate_avg": round(sum(sell_rates) / len(sell_rates), 6),
        "latest_quote_age_days": (today - latest_quote).days,
    }


def detect_sell_rate_drift(
    history: Sequence[Mapping[str, object]],
    current_metrics: Mapping[str, object],
    *,
    z_threshold: float = 3.0,
    min_history: int = 5,
) -> DriftResult | None:
    """Compare the current average sell rate with previous recorded runs."""
    current_value = current_metrics.get("sell_rate_avg")
    if not isinstance(current_value, (int, float)) or isinstance(current_value, bool):
        return None

    history_values: list[float] = []
    for record in history:
        metrics = record.get("metrics")
        if not isinstance(metrics, Mapping):
            continue
        value = metrics.get("sell_rate_avg")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            history_values.append(float(value))

    return detect_drift(
        history_values,
        float(current_value),
        z_threshold=z_threshold,
        min_history=min_history,
    )


def build_drift_metrics(drift: DriftResult | None) -> dict[str, object]:
    """Expose drift diagnostics without changing quality-gate decisions."""
    if drift is None:
        return {
            "sell_rate_drift_anomaly": False,
            "sell_rate_drift_z_score": None,
        }

    return {
        "sell_rate_drift_anomaly": drift.is_anomaly,
        "sell_rate_drift_z_score": drift.z_score,
    }


def build_metric_alerts(metrics: Mapping[str, object]) -> list[Alert]:
    """Build non-blocking alerts for metric anomalies."""
    alerts: list[Alert] = []

    sell_rate_avg = metrics.get("sell_rate_avg")
    if (
        isinstance(sell_rate_avg, (int, float))
        and not isinstance(sell_rate_avg, bool)
        and not USD_BRL_MIN <= sell_rate_avg <= USD_BRL_MAX
    ):
        alerts.append(
            Alert(
                severity=Severity.WARNING,
                check_name="sell_rate_range",
                message=(
                    "sell rate average outside plausible range "
                    f"[{USD_BRL_MIN}, {USD_BRL_MAX}]: {sell_rate_avg!r}"
                ),
            )
        )

    if metrics.get("sell_rate_drift_anomaly") is True:
        z_score = metrics.get("sell_rate_drift_z_score")
        alerts.append(
            Alert(
                severity=Severity.WARNING,
                check_name="sell_rate_drift",
                message=f"sell rate average drift detected (z_score={z_score!r})",
            )
        )

    return alerts


def collect_run_metrics(
    history_path: Path,
    silver_records: Sequence[Mapping[str, object]],
    *,
    reference_date: date | None = None,
) -> dict[str, object]:
    """Collect current Silver metrics and compare them with recorded runs."""
    metrics = summarize_silver(silver_records, reference_date=reference_date)
    drift = detect_sell_rate_drift(read_history(history_path), metrics)
    metrics.update(build_drift_metrics(drift))
    return metrics


def emit_metric_alerts(
    metrics: Mapping[str, object],
    *,
    channel: Callable[[list[Alert]], None] = console_alerter,
) -> list[Alert]:
    """Send metric alerts without affecting the quality gate."""
    alerts = build_metric_alerts(metrics)
    if alerts:
        channel(alerts)
    return alerts
