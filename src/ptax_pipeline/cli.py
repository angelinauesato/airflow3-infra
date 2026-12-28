from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

from .ingestion import ingest_period


def _parse_date(value: str) -> date:
    return date.fromisoformat(value)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=_parse_date, default=date.today() - timedelta(days=90))
    parser.add_argument("--end", type=_parse_date, default=date.today())
    parser.add_argument("--until", choices=["bronze", "silver", "gold"], default="bronze")
    parser.add_argument("--reference_date", type=_parse_date, default=None)

    args = parser.parse_args(argv)

    bronze = ingest_period(args.start, args.end)
    print(f"Bronze: {bronze}")
    if args.until == "bronze":
        return

    try:
        from .config import SILVER_DIR
        from .silver import build_silver, read_bronze_csv, write_silver
    except ImportError:
        print("Silver not available")
        return

    raw = read_bronze_csv(bronze)
    silver_records, gate = build_silver(raw, reference_date=args.reference_date)
    silver_name = Path(bronze).name.replace("usd_brl_", "usd_brl_silver_")
    silver = write_silver(silver_records, SILVER_DIR / silver_name)
    print(f"Silver: {silver} (source/freshness: gate {'OK' if gate.passed else 'FAILED'})")
    if args.until == "silver":
        return

    try:
        import pandas as pd

        from .config import GOLD_DIR
        from .gold import build_gold, write_gold
        from .quality.criticality import enforce_gate
        from .quality.expectations import validate_silver
    except ImportError:
        print("Gold not available")
        return

    report = validate_silver(pd.DataFrame(silver_records))

    try:
        from datetime import UTC, datetime

        from .config import DATA_DIR
        from .metrics import collect_run_metrics, emit_metric_alerts
        from .observability import console_alerter, emit_alerts, record_run
    except ImportError:
        print("Observability not available")
        pass
    else:
        history_path = DATA_DIR / "quality_results" / "ptax.jsonl"
        metrics = collect_run_metrics(
            history_path,
            silver_records,
            reference_date=args.reference_date,
        )
        record_run(
            report,
            path=history_path,
            run_id=datetime.now(UTC).strftime("%Y%m%d%H%M%S"),
            extra_metrics=metrics,
        )
        emit_alerts(report, channel=console_alerter)
        emit_metric_alerts(metrics, channel=console_alerter)

    enforce_gate(report)
    gold = write_gold(build_gold(silver_records), GOLD_DIR / "usd_brl_gold_monthly.csv")
    print(f"Gold: {gold} (GREAT Expectations gate: {'OK' if gate.passed else 'FAILED'})")


if __name__ == "__main__":
    main()
