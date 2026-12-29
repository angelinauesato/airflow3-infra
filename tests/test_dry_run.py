from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _PROJECT_ROOT / "scripts" / "dry_run_silver.py"


def test_dry_run_script_succeeds_up_to_silver() -> None:
    env = {**os.environ, "PYTHONPATH": str(_PROJECT_ROOT / "src")}

    proc = subprocess.run(
        [sys.executable, str(_SCRIPT)],
        cwd=_PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 0, proc.stderr
    assert "Dry run OK: 2 silver records" in proc.stdout
    assert "2 csv rows written" in proc.stdout
    assert "gate passed" in proc.stdout
