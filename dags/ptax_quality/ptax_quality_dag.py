from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator


def ingest_bronze(**context: object) -> str:
    """Fetch the BCB bulletin and return its Bronze path."""
    from ptax_pipeline.ingestion import ingest_period

    logical_date = cast(Any, context["logical_date"])
    start = logical_date.date()
    return str(ingest_period(start, start))


def build_silver(bronze_path: str) -> str:
    """Transform the Bronze CSV and return its Silver path."""
    from ptax_pipeline.config import SILVER_DIR
    from ptax_pipeline.silver import build_silver as transform_silver
    from ptax_pipeline.silver import read_bronze_csv, write_silver

    source = Path(bronze_path)
    records, _ = transform_silver(read_bronze_csv(source))
    destination = SILVER_DIR / source.name.replace("usd_brl_", "usd_brl_silver_")
    return str(write_silver(records, destination))


def validate_quality(silver_path: str, **context: object) -> str:
    """Record and announce validation before enforcing the quality gate."""
    import pandas as pd

    from ptax_pipeline.config import DATA_DIR
    from ptax_pipeline.metrics import collect_run_metrics, emit_metric_alerts
    from ptax_pipeline.observability import console_alerter, emit_alerts, record_run
    from ptax_pipeline.quality.criticality import enforce_gate
    from ptax_pipeline.quality.expectations import validate_silver
    from ptax_pipeline.silver import read_bronze_csv

    report = validate_silver(pd.DataFrame(read_bronze_csv(Path(silver_path))))
    logical_date = cast(Any, context["logical_date"])
    run_id = logical_date.strftime("%Y%m%d%H%M%S")
    history_path = DATA_DIR / "quality_results" / "ptax.jsonl"
    metrics = collect_run_metrics(history_path, read_bronze_csv(Path(silver_path)))
    record_run(report, path=history_path, run_id=run_id, extra_metrics=metrics)
    emit_alerts(report, channel=console_alerter)
    emit_metric_alerts(metrics, channel=console_alerter)
    enforce_gate(report)
    return silver_path


def build_gold(silver_path: str) -> str:
    """Aggregate the approved Silver CSV and return the Gold path."""
    from ptax_pipeline.config import GOLD_DIR
    from ptax_pipeline.gold import build_gold as aggregate_gold
    from ptax_pipeline.gold import write_gold
    from ptax_pipeline.silver import read_bronze_csv

    records = aggregate_gold(read_bronze_csv(Path(silver_path)))
    return str(write_gold(records, GOLD_DIR / "usd_brl_gold_monthly.csv"))


with DAG(
    dag_id="ptax_quality_pipeline",
    schedule="30 19 * * 1-5",
    start_date=datetime(2024, 1, 1, tzinfo=UTC),
    catchup=False,
    tags=["ptax", "quality", "api"],
    default_args={"retries": 1, "retry_delay": timedelta(minutes=5)},
) as dag:
    ingest_bronze_task = PythonOperator(
        task_id="ingest_bronze",
        python_callable=ingest_bronze,
    )
    build_silver_task = PythonOperator(
        task_id="build_silver",
        python_callable=build_silver,
        op_kwargs={"bronze_path": "{{ ti.xcom_pull(task_ids='ingest_bronze') }}"},
    )
    validate_quality_task = PythonOperator(
        task_id="validate_quality",
        python_callable=validate_quality,
        op_kwargs={"silver_path": "{{ ti.xcom_pull(task_ids='build_silver') }}"},
    )
    build_gold_task = PythonOperator(
        task_id="build_gold",
        python_callable=build_gold,
        op_kwargs={"silver_path": "{{ ti.xcom_pull(task_ids='validate_quality') }}"},
    )

    ingest_bronze_task >> build_silver_task >> validate_quality_task >> build_gold_task
