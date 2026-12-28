"""Environment smoke test.

If this passes, the environment is ready to start Lesson 1. It does not test data yet,
only that Python, the project package, base dependencies and folders are in place.
"""
import sys
from pathlib import Path


def test_minimum_python_version() -> None:
    """CONDITION: Python >= 3.11 (the Docker environment ships 3.12)."""
    assert sys.version_info >= (3, 11)


def test_base_dependencies_available() -> None:
    """CONDITION: requests and pytest must be installed."""
    import pytest as _pytest  # noqa: F401
    import requests  # noqa: F401


def test_project_package_importable() -> None:
    """CONDITION: ptax_pipeline is on the PYTHONPATH (src/)."""
    import ptax_pipeline

    assert ptax_pipeline.__version__


def test_config_loads_base_constants() -> None:
    """CONDITION: base config (API URL and schema) is available."""
    from ptax_pipeline.config import BCB_PTAX_BASE_URL, EXPECTED_FIELDS

    assert BCB_PTAX_BASE_URL.startswith("https://")
    assert "sell_price" in EXPECTED_FIELDS


def test_data_folders_exist() -> None:
    """CONDITION: the Bronze layer exists and is ready to receive data."""
    from ptax_pipeline.config import BRONZE_DIR

    assert Path(BRONZE_DIR).is_dir()
