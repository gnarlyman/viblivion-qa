import argparse
import json
import lzma
import os
from types import SimpleNamespace

import pytest

from vibqa.play import apparel, cli, replay_gate
from vibqa.play.soak import ChapterWriter, benchmarks, corpus


def put(path, *records):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = b"".join(json.dumps(r).encode() + b"\n" for r in records)
    path.write_bytes(lzma.compress(data) if path.suffix == ".xz" else data)


def run(tmp_path, *args):
    parser = argparse.ArgumentParser()
    cli.add_play_parser(parser.add_subparsers())
    opts = parser.parse_args(["play", "benchmark", *map(str, args)])
    return cli.play_main(SimpleNamespace(artifacts_root=tmp_path, game_dir=tmp_path), opts)


def test_cli_legacy_inventory_and_cache(tmp_path, monkeypatch, capsys):
    root = tmp_path / "ai_sessions"
    folder = root / "run"
    fid = "00000BAD"
    piece = apparel.Piece("Iron helm", 1, 2, 6, False)
    catalog = dict(apparel=apparel.Catalog({fid: piece}), weights={fid: 6}, name_of=lambda ref, f: piece.name)
    monkeypatch.setattr(benchmarks, "_catalog", lambda esm, cache: catalog)

    def roles(observation, _):  # two selectors that disagree on what is not worn, whatever the live ones say
        (item,) = observation["pack"]["items"]
        return set() if item.get("equipped") else {fid}, {fid}

    monkeypatch.setattr(benchmarks, "legacy_roles", roles)
    pack = dict(items_complete=True, items=[dict(id=fid, count=1)])
    put(folder / "result.json", {})
    put(
        folder / "turns.jsonl.xz",
        dict(turn=1, after=dict(possessions=pack)),
        dict(turn=2, after=dict(possessions=pack)),
    )
    node = root / "_nodes/run_t00002/node.json"
    put(node, dict(session_id="run", turn=2))
    out = tmp_path / "report.json"
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    assert run(tmp_path, "--suite", "all", "--json-out", out) == 0
    report = json.loads(out.read_bytes())
    assert report["sessions"] == 1 and report["combat"]["attacks"] == 0
    inv = report["inventory"]
    assert inv["saved_nodes"] == inv["session_observations"] == inv["node_observations"] == 1
    assert inv["keep_drop_conflicts"] == inv["conflicting_observations"] == 2
    assert not inv["passed"] and inv["distinct_conflicting_forms"] == 1
    assert all(p.read_bytes() == data for p, data in before.items())
    with monkeypatch.context() as m:
        m.setattr(corpus, "populate", lambda _: pytest.fail("warm run re-extracted the corpus"))
        assert run(tmp_path, "--suite", "inventory", "--json-out", out) == 0
        assert "cached" in capsys.readouterr().out
        assert "combat" not in json.loads(out.read_bytes())
    put(
        node,
        dict(session_id="run", turn=2, possessions=dict(pack, items=[dict(id=fid, count=1, equipped=True)])),
    )
    assert run(tmp_path, "--suite", "inventory", "--json-out", out) == 0
    assert json.loads(out.read_bytes())["inventory"]["keep_drop_conflicts"] == 1
    assert run(tmp_path, "--json-out", folder / "result.json") == 1
    assert (folder / "result.json").read_bytes() == before[folder / "result.json"]


def test_actual_forecast_join_sealed_turn_and_recent_limit(tmp_path):
    root = tmp_path / "ai_sessions"
    folder = root / "run"
    put(root / "old/result.json", {})
    os.utime(root / "old/result.json", (1, 1))
    put(root / "old/turns.jsonl", dict(turn=0))
    put(root / "live/turns.jsonl", dict(turn=1))
    put(folder / "result.json", {})
    cases, _ = replay_gate.load(replay_gate.DEFAULT)
    case = cases["combat/batch1_neutral_118/471"]
    ctx = case["context"]
    action = case["inputs"]["action"]
    step = dict(revision=ctx["revision"], sim_frame=ctx["sim_frame"])
    with ChapterWriter(folder) as writer:
        writer.append("turns", dict(turn=471, model_turn=4, action=action, result=case["observed"]["result"]))
        writer.append("turns", dict(turn=500, model_turn=5, action=action, result={"stop_reason": "lost"}))
    put(
        folder / "situation/decisions.jsonl",
        dict(step, turn=4, action=action),
        dict(step, turn=5, action=dict(action, ref="wrong_target")),
    )
    put(folder / "situation/beliefs.jsonl", dict(step, player=ctx["player"], hostiles=ctx["hostiles"]))
    path = folder / "situation/forecasts.jsonl"
    put(path, dict(step, exchange=case["observed"]["forecast"]))
    out = tmp_path / "out.json"
    args = ("--suite", "combat", "--recent", 1, "--json-out", out)
    assert run(tmp_path, *args) == 0
    data = json.loads(out.read_bytes())
    assert data["newest"] == "run" and data["sessions"] == 1 and "inventory" not in data
    result = data["combat"]
    assert result["player_dps"] == 14
    assert result["attacks"] == result["kills"] == result["timed"] == 1
    assert result["excluded"] == {"missing_belief": 1}
    assert result["recorded_forecasts"]["attacks"] == 1
    put(path, dict(step, sim_frame=0, exchange=case["observed"]["forecast"]))
    assert run(tmp_path, *args) == 0
    assert json.loads(out.read_bytes())["combat"]["recorded_forecasts"]["attacks"] == 0
    assert len(list(corpus.sources(root))) == 2
    assert run(tmp_path, "--recent", 0) == 1


def test_empty_corpus_and_broken_seal_fail_closed(tmp_path):
    folder = tmp_path / "ai_sessions/run"
    put(folder / "result.json", {})
    assert run(tmp_path, "--suite", "combat") == 1
    with ChapterWriter(folder) as writer:
        writer.append("turns", {"turn": 0})
        last = writer.current
    assert run(tmp_path, "--suite", "combat") == 0
    (last / "turns.jsonl.xz").write_bytes(b"")
    assert run(tmp_path, "--suite", "combat") == 1
