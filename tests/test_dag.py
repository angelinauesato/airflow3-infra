from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("airflow")

# Each course lives in its own directory under dags/.
_DAG_REL = Path("data-engineering-qa-automated-tests") / "ptax_quality_dag.py"
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_CANDIDATES = [_PROJECT_ROOT / "dags" / _DAG_REL, Path("/opt/airflow/dags") / _DAG_REL]
DAG_PATH = next((p for p in _CANDIDATES if p.exists()), _CANDIDATES[0])


def _load_dag_module():
    spec = importlib.util.spec_from_file_location("ptax_quality_dag", DAG_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dag = _load_dag_module().dag


def test_dag_loads_without_parsing_error() -> None:
    assert dag.dag_id == "ptax_quality_pipeline"


def test_dag_has_expected_tasks() -> None:
    assert set(dag.task_ids) == {
        "ingest_bronze",
        "build_silver",
        "validate_quality",
        "build_gold",
    }


def test_build_gold_is_downstream_of_quality_validation() -> None:
    assert "validate_quality" in dag.get_task("build_gold").upstream_task_ids
