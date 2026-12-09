"""H-144: a named Retail reference whose state log can't be read must fail loudly."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from vibqa.runners.viblivion_runner import _load_retail_reference_for_scenario


class _FakeDb:
    def __init__(self, runs: dict[int, dict[str, Any]]) -> None:
        self._runs = runs

    def get_run(self, run_id: int) -> dict[str, Any] | None:
        return self._runs.get(run_id)

    def list_runs(self, **_: Any) -> list[dict[str, Any]]:
        return list(self._runs.values())


def _run(run_id: int, rel: str) -> dict[str, Any]:
    return {
        "id": run_id,
        "status": "ok",
        "summary": {"weather_sync": True},
        "artifacts": [{"kind": "state_log", "rel_path": rel}],
    }


def test_named_retail_run_with_unreadable_state_log_raises(tmp_path: Path) -> None:
    other = tmp_path / "runs" / "2" / "state.log"
    other.parent.mkdir(parents=True)
    other.write_text("", encoding="utf-8")
    db = _FakeDb({1: _run(1, "runs/1/state.log"), 2: _run(2, "runs/2/state.log")})
    cfg = SimpleNamespace(artifacts_root=tmp_path, golden_dir=tmp_path / "golden")
    with pytest.raises(FileNotFoundError, match=r"#1 .*no readable state log"):
        _load_retail_reference_for_scenario(
            cfg, db, "s_x", retail_run_id=1, weather_sync=True  # type: ignore[arg-type]
        )


def test_without_a_named_run_missing_logs_still_return_empty(tmp_path: Path) -> None:
    db = _FakeDb({1: _run(1, "runs/1/state.log")})
    cfg = SimpleNamespace(artifacts_root=tmp_path, golden_dir=tmp_path / "golden")
    assert _load_retail_reference_for_scenario(
        cfg, db, "s_x", weather_sync=True  # type: ignore[arg-type]
    ) == ([], {}, [])
