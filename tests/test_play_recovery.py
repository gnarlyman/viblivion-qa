from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from vibqa.config import AppConfig
from vibqa.play import cli
from vibqa.play import session as S
from vibqa.runners import viblivion_runner


def _args(*extra: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    cli.add_play_parser(parser.add_subparsers(dest="cmd"))
    return parser.parse_args(
        [
            "play",
            "start",
            "--goal",
            "new_game",
            "--build-id",
            "135",
            "--session-id",
            "first",
            "--max-turns",
            "20",
            "--max-active-ms",
            "20000",
            "--wall-limit-s",
            "50",
            *extra,
        ]
    )


def _result(reason: str = "dead", **overrides: Any) -> dict[str, Any]:
    return {
        "stop_reason": reason,
        "verdict": "passed" if reason == "complete" else "failed",
        "nodes": [{"node_id": "save-1"}],
        "model_turns": 4,
        "virtual_ms": 3000,
        "wall_s": 1.0,
        "cost_usd": 0.25,
        "sandbox_removed": True,
        "oblivion_processes_after": [],
        "failure_context": {"target": "Rat"},
        **overrides,
    }


class FakeLaunches:
    def __init__(self, cfg: AppConfig, monkeypatch: pytest.MonkeyPatch) -> None:
        self.cfg = cfg
        self.results: list[dict[str, Any]] = []
        self.events: list[tuple[str, str]] = []
        self.options: list[S.PlayOptions] = []
        self.rules: list[str] = []
        self.time = 0.0
        self.refused_node = ""
        monkeypatch.setattr(cli, "monotonic", lambda: self.time)
        monkeypatch.setattr(cli, "_make_driver", self.make_driver)
        monkeypatch.setattr(S, "new_session_id", lambda: f"retry-{len(self.options)}")
        monkeypatch.setattr(S, "PlaySession", self.make_session)
        monkeypatch.setattr(
            viblivion_runner, "_pick_viblivion_build", lambda *_: {"id": 135, "exe_path": "fake.exe"}
        )

    def make_driver(self, cfg: AppConfig, args: argparse.Namespace, directory: Path, rules: str) -> Any:
        self.rules.append(rules)
        self.events.append(("driver", directory.name))
        return SimpleNamespace(name=args.driver or cfg.play.driver_provider, model="example")

    def make_session(self, *_: Any, options: S.PlayOptions, session_id: str, **_kwargs: Any) -> Any:
        self.events.append(("created", session_id))
        self.options.append(options)
        if self.refused_node and options.from_node == self.refused_node:
            raise ValueError("invalid checkpoint lineage")

        def run() -> dict[str, Any]:
            self.events.append(("run", session_id))
            result = self.results.pop(0)
            self.time += result.pop("elapsed", 7)
            self.events.append(("returned", session_id))
            return {"session_id": session_id, **result}

        return SimpleNamespace(run=run)


@pytest.fixture
def launcher(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeLaunches:
    cfg = AppConfig(
        repo_root=Path(__file__).resolve().parents[1],
        viblivion_repo=tmp_path / "repo",
        game_dir=tmp_path / "game",
        retail_exe=tmp_path / "retail.exe",
        standins_dir=tmp_path / "standins",
        artifacts_root=tmp_path / "artifacts",
    )
    return FakeLaunches(cfg, monkeypatch)


def _output(capsys: pytest.CaptureFixture[str]) -> list[dict[str, Any]]:
    decoder = json.JSONDecoder()
    remaining = capsys.readouterr().out.strip()
    records = []
    while remaining:
        value, end = decoder.raw_decode(remaining)
        records.append(value)
        remaining = remaining[end:].lstrip()
    return records


@pytest.mark.parametrize("mode, expected", [
    ("combined", (16, 17000, 43.0)), ("turns", (16, None, None)),
    ("active", (None, 17000, None)), ("wall", (None, None, 43.0)),
    ("unlimited", (None, None, None)),
])
def test_only_selected_limits_follow_recovery(launcher, mode, expected):
    launcher.results = [_result(), _result("complete")]
    assert cli._start(launcher.cfg, _args("--limit-mode", mode)) == 0
    branch = launcher.options[1]
    assert (branch.max_turns, branch.max_active_ms, branch.wall_limit_s) == expected


def test_disabled_limits_do_not_exhaust_recovery(launcher):
    launcher.results = [_result(model_turns=250, virtual_ms=70_000, elapsed=80), _result("complete")]
    assert cli._start(launcher.cfg, _args("--limit-mode", "unlimited")) == 0
    assert len(launcher.options) == 2


@pytest.mark.parametrize("seconds", ["nan", "inf", "0", "-1"])
def test_invalid_time_limit_cannot_become_unlimited(launcher, seconds):
    with pytest.raises(SystemExit, match="positive"):
        cli._start(launcher.cfg, _args("--limit-mode", "wall", "--wall-limit-s", seconds))
    assert not launcher.events


@pytest.mark.parametrize("reason", ["dead", "load_menu"])
def test_default_recovers_latest_save_with_new_driver_and_shared_limits(
    reason: str,
    launcher: FakeLaunches, capsys: pytest.CaptureFixture[str]
) -> None:
    launcher.results = [
        _result(reason, nodes=[{"node_id": "older"}, {"node_id": "latest"}, {"error": "save failed"}]),
        _result("complete", model_turns=3, virtual_ms=4000, cost_usd=0.5),
    ]
    assert cli._start(launcher.cfg, _args("--skip-idle-check")) == 0
    first, branch = launcher.options
    assert first.skip_idle_check and not branch.skip_idle_check
    assert branch.from_node == "latest"
    assert (branch.max_turns, branch.max_active_ms, branch.wall_limit_s) == (16, 17000, 43.0)
    assert branch.recovery == {"session_id": "first", "reason": reason, "failure": {"target": "Rat"}}
    assert launcher.events == [
        ("driver", "first"),
        ("created", "first"),
        ("run", "first"),
        ("returned", "first"),
        ("driver", "retry-1"),
        ("created", "retry-1"),
        ("run", "retry-1"),
        ("returned", "retry-1"),
    ]
    _, announcement, summary = _output(capsys)
    assert announcement["recovery"] == branch.recovery and announcement["from_node"] == "latest"
    assert [run["session_id"] for run in summary["attempts"]] == ["first", "retry-1"]
    assert [run["stop_reason"] for run in summary["attempts"]] == [reason, "complete"]
    assert summary["aggregate"] == {"model_turns": 7, "virtual_ms": 7000, "wall_s": 14.0, "cost_usd": 0.75}


@pytest.mark.parametrize("provider", ["codex-cli", "openai-compatible", "deepseek"])
def test_unpriced_drivers_recover_without_claiming_zero_cost(launcher, capsys, provider):
    launcher.results = [_result(cost_usd=None), _result("complete", cost_usd=None)]
    args = _args("--driver", provider, "--model", "model", "--no-driver-images")
    assert cli._start(launcher.cfg, args) == 0
    assert len(launcher.options) == 2
    assert not any(o.driver_images for o in launcher.options)
    assert len(launcher.rules) == 2 and all("text-only" in r for r in launcher.rules)
    assert all("requests a screenshot" not in r for r in launcher.rules)
    assert launcher.options[1].from_node == "save-1"
    assert _output(capsys)[-1]["aggregate"]["cost_usd"] is None


def test_deepseek_text_only_model_disables_screenshots_and_rejects_an_explicit_flag(launcher, capsys):
    launcher.results = [_result("complete")]
    args = _args("--driver", "deepseek", "--model", "deepseek-v4-pro")
    assert cli._start(launcher.cfg, args) == 0
    assert len(launcher.options) == 1 and not launcher.options[0].driver_images
    assert "text-only" in launcher.rules[0]
    with pytest.raises(SystemExit, match="text-only"):
        cli._start(
            launcher.cfg,
            _args("--driver", "deepseek", "--model", "deepseek-v4-pro", "--driver-images"),
        )
    assert len(launcher.options) == 1


@pytest.mark.parametrize("sid", ["..", "../outside", "C:\\elsewhere"])
def test_session_id_cannot_escape_session_root(launcher, sid):
    with pytest.raises(SystemExit, match="session ID"):
        cli._start(launcher.cfg, _args("--session-id", sid))
    assert not launcher.events


def test_recovery_falls_back_to_starting_node_at_most_once(launcher: FakeLaunches) -> None:
    launcher.results = [_result("stalled", nodes=[]), _result(nodes=[])]
    assert cli._start(launcher.cfg, _args("--from-node", "start", "--recoveries", "3")) == 1
    assert [opt.from_node for opt in launcher.options] == ["start", "start"]
    assert launcher.options[1].recovery["reason"] == "stalled"


@pytest.mark.parametrize(("flags", "attempts"), [([], 2), (["--recoveries", "3"], 4)])
def test_recovery_count_caps_distinct_branches(
    launcher: FakeLaunches, flags: list[str], attempts: int
) -> None:
    launcher.results = [_result(nodes=[{"node_id": f"node-{i}"}]) for i in range(4)]
    assert cli._start(launcher.cfg, _args(*flags)) == 1
    assert len(launcher.options) == attempts
    assert [opt.from_node for opt in launcher.options[1:]] == [f"node-{i}" for i in range(attempts - 1)]


@pytest.mark.parametrize(
    ("flags", "result"),
    [
        (["--recoveries", "0"], {}),
        (["--driver", "mock", "--recoveries", "3"], {}),
        (["--driver", "external"], {}),
        (["--goal", "weye_exit"], {}),
        ([], {"nodes": [{"error": "no save"}]}),
        ([], {"sandbox_removed": False}),
        ([], {"oblivion_processes_after": ["Oblivion64.exe:9"]}),
        ([], {"oblivion_processes_after": None}),
        ([], {"result_write_error": "disk error"}),
        ([], {"model_turns": 20}),
        ([], {"virtual_ms": 20000}),
        ([], {"elapsed": 50}),
        ([], {"model_turns": None}),
    ],
)
def test_recovery_refuses_unsafe_or_unbudgeted_attempts(
    launcher: FakeLaunches, flags: list[str], result: dict[str, Any]
) -> None:
    launcher.results = [_result(**result)]
    assert cli._start(launcher.cfg, _args(*flags)) == 1
    assert len(launcher.options) == 1


@pytest.mark.parametrize(
    "reason", ["stopped", "paused", "max_turns", "max_active_ms", "wall_limit", "error", "interrupted"]
)
def test_recovery_only_retries_death_or_stall(launcher: FakeLaunches, reason: str) -> None:
    launcher.results = [_result(reason)]
    assert cli._start(launcher.cfg, _args()) == 1
    assert len(launcher.options) == 1


def test_recovery_uses_session_validation_and_reports_refusal(
    launcher: FakeLaunches, capsys: pytest.CaptureFixture[str]
) -> None:
    launcher.results = [_result()]
    launcher.refused_node = "save-1"
    assert cli._start(launcher.cfg, _args()) == 1
    _, summary = _output(capsys)
    assert summary["recovery_refused"]["reason"] == "invalid checkpoint lineage"
    assert summary["recovery_refused"]["from_node"] == "save-1"
    assert [event for event, _ in launcher.events].count("run") == 1


def test_recovery_count_is_bounded_by_parser() -> None:
    with pytest.raises(SystemExit, match="2"):
        _args("--recoveries", "4")
