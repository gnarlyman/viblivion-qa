"""Discovery must enforce model and shim provenance beyond a resumed checkpoint."""

from __future__ import annotations

import hashlib
import json

import pytest

from tests.test_play_breadcrumb_audit import make_attempt, model_evidence, write_json, write_rows
from tests.test_play_clean_nodes import _fixture
from vibqa.compare.ess_diff import parse_ess
from vibqa.config import DEFAULT_REPO_ROOT
from vibqa.play import checkpoints, discovery, protocol
from vibqa.play.breadcrumb_audit import load_attempt
from vibqa.play.drivers import DecisionRequest, user_prompt
from vibqa.play.judge import judge_for, load_goal


def _physical(folder, turns, *, actor, phase, action, commands="", stop="completed", **changed):
    before = turns[-1]["after"]
    seq = before["seq"]
    outcome = {
        "stop_reason": stop, "frames_run": 30, "settle_frames": 0,
        "delivered": {"key_down": int("key_down" in commands), "key_up": int("key_up" in commands)},
    }
    after = {**before, **outcome, **changed, "seq": seq + 1, "frame": before["frame"] + 30}
    compiled = f"turn {seq}\nframes 30\nstop_on_target 0\n{commands}end\n"
    row = dict(
        turn=len(turns), attempt=0, seq=seq, actor=actor, phase=phase, action=action,
        before=before, after=after, compiled=compiled, result=outcome,
    )
    (folder / "mailbox" / f"act_{seq:06d}.txt").write_text(compiled, encoding="ascii")
    write_json(folder / "mailbox" / f"obs_{seq + 1:06d}.json", after)
    turns.append(row)
    return row


def _interaction(folder, manifest, result, status, turns, calls, raw):
    turns[-1]["after"].update(pos=[10.0, 20.0, 30.0], rot=[0.0, 1.0], fade_lock=0, watch={})
    write_json(folder / "mailbox" / "obs_000001.json", turns[-1]["after"])
    saved = _physical(
        folder, turns, actor="harness", phase="checkpoint", action={"type": "press", "key": "quicksave"},
        commands="0 key_down 0x3F\n3 key_up 0x3F\n",
    )
    _physical(folder, turns, actor="harness", phase="checkpoint", action={"type": "wait", "ms": 500})
    selected = _physical(
        folder, turns, actor="model", phase="play", action={"type": "activate"},
        commands="0 key_down 0x39\n3 key_up 0x39\n", stop="cell_changed", cell_id="0x000272F2",
    )
    reply = {"action": selected["action"], "why": "Try the door.", "note": "Continue."}
    meta = {"call": 0, "error": None, "latency_s": 1.1, "source": "model"}
    selected.update(
        model_turn=1, model_obs={"mode": "game"},
        decision={"source": "model", "calls": [meta], "why": reply["why"], "note": reply["note"]},
    )
    calls.append({
        "turn": 1, **meta, "valid": True, **model_evidence(manifest["driver"], 1, reply),
        "prompt": user_prompt(DecisionRequest(
            goal_text=manifest["goal_text"], rules_text="", note=turns[1]["decision"]["note"],
            recent=[{"turn": 0, "action": turns[1]["action"], "stop_reason": None, "last": None}],
            observation=selected["model_obs"], turn=1,
        )),
    })
    events = [json.loads(line) for line in (folder / "events.jsonl").read_bytes().splitlines()]
    events.append({"actor": "model", "model_turn": 1, "model_obs": selected["model_obs"], **reply})
    write_rows(folder / "driver_io.jsonl", calls)
    write_rows(folder / "events.jsonl", events)
    nid = checkpoints.node_id(folder.name, saved["turn"])
    node = {
        "node_id": nid, "session_id": folder.name, "turn": saved["turn"],
        "goal": manifest["goal"], "parent": manifest["from_node"],
        "build": {key: manifest["build"].get(key) for key in ("id", "label", "git_sha")},
        "save_sha256": hashlib.sha256(raw).hexdigest(), "save_bytes": len(raw),
        **{key: saved["after"][key] for key in ("cell_id", "pos", "rot", "watch")},
    }
    out = checkpoints.nodes_root(folder.parent) / nid
    out.mkdir()
    (out / "save.ess").write_bytes(raw)
    write_json(out / "node.json", node)
    result.update(nodes=[node], records=len(turns), model_calls=2, model_turns=2, harness_turns=2)
    status.update(records=len(turns), model_calls=2, turn=2, seq=selected["after"]["seq"])


@pytest.fixture
def resumed(tmp_path):
    parent, _ = _fixture(tmp_path, "title", plan=None)
    parent_dir = checkpoints.nodes_root(tmp_path) / parent["node_id"]
    source = DEFAULT_REPO_ROOT / "docs" / "issues" / "G-108" / "sanctum.ess"
    raw = source.read_bytes()
    save = parse_ess(source)
    parent["save_sha256"] = hashlib.sha256(raw).hexdigest()
    parent["cell_id"] = f"{save.pc_cell_id:08X}"
    parent["build"] = {"id": 1, "git_sha": "b" * 40}
    (parent_dir / "save.ess").write_bytes(raw)
    write_json(parent_dir / "node.json", parent)

    folder = tmp_path / "resumed"
    result, status, turns, calls = make_attempt(folder, passed=False, driver="codex-cli")
    manifest = json.loads((folder / "manifest.json").read_bytes())
    manifest.update(
        from_node=parent["node_id"],
        lineage=checkpoints.lineage(tmp_path, parent["node_id"]),
        seed_save_sha256=parent["save_sha256"],
        origin_assisted=False,
    )
    manifest["options"]["from_node"] = parent["node_id"]
    first = turns[0]["before"]
    first.update(
        mode=1, top_menu=0, cell_id=protocol.fmt_id(save.pc_cell_id), pos=list(save.pc_pos),
        cflags=1, valid={"player": True, "cell": True},
    )
    write_json(folder / "mailbox" / "obs_000000.json", first)
    proof = {
        "save_cell": f"{save.pc_cell_id:08X}",
        "save_pos": [round(x, 3) for x in save.pc_pos],
        "obs_cell": protocol.fmt_id(save.pc_cell_id),
        "obs_pos": list(save.pc_pos),
        "dist": 0.0,
        "valid": first["valid"],
        "save_worldspace": False,
        "ok": True,
    }
    launch = result["run"]["launches"][0]
    launch["env"]["VIBQA_ANCHOR_MODE"] = "world"
    del launch["env"]["VIBQA_TURN_NEW_GAME"]
    launch["ini_overrides"][0][2] = "weye"
    result["run"].update(origin_assisted=False, first_obs_check=proof)
    _interaction(folder, manifest, result, status, turns, calls, raw)
    goal = load_goal("new_game")
    independent = judge_for("new_game", goal)(turns, goal, forced_stop=False)
    result.update(
        from_node=parent["node_id"], first_obs_check=proof,
        verdict=independent["verdict"], verdict_reasons=independent["reasons"],
        judge_checks={
            **independent["checks"], "assisted": False, "origin_verified": True,
            "from_node": parent["node_id"],
        },
    )
    write_json(folder / "manifest.json", manifest)
    write_json(folder / "result.json", result)
    write_rows(folder / "status.jsonl", [status])
    write_rows(folder / "turns.jsonl", turns)
    return folder, manifest, result, turns, calls, parent_dir


def test_discovery_accepts_an_audited_resume_and_keeps_breadcrumbs_fresh_only(resumed):
    folder, *_ = resumed
    report = discovery.discover(folder.parent, [folder.name], 1)
    assert report["rejected"] == []
    selected, = report["candidates"]
    assert selected["node_id"] == "resumed_t00002" and selected["kind"] == "cell_change"
    with pytest.raises(ValueError, match="seeded, resumed, assisted or operator-controlled"):
        load_attempt(folder, require_pass=False)


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("assisted_ancestry", "assisted ancestry"),
        ("stop", "operator-controlled"),
        ("human", "unrecognized actor"),
        ("marker", "forbidden raw or marker"),
        ("injected", "injected or saved-game"),
        ("extra_shim", "extra shim inputs"),
        ("missing_model", "missing or repeated model calls"),
        ("verdict", "independent continuation judge"),
        ("seed_hash", "parent save and build"),
        ("goal_hash", "attempt identity"),
        ("wrong_build", "session ran build 1 instead of 2"),
    ],
)
def test_continuation_controls_fail_closed(resumed, fault, reason):
    folder, manifest, result, turns, calls, parent_dir = resumed
    if fault == "assisted_ancestry":
        path = folder.parent / "title" / "turns.jsonl"
        history = [json.loads(line) for line in path.read_bytes().splitlines()]
        history[0]["actor"] = "human"
        write_rows(path, history)
    elif fault == "stop":
        write_rows(folder / "control.jsonl", [{"cmd": "stop"}])
    elif fault == "human":
        turns[-1]["actor"] = "human"
    elif fault == "marker":
        turns[-1]["action"]["marker"] = 1
    elif fault == "injected":
        turns[-1]["injected"] = True
    elif fault == "extra_shim":
        next_seq = turns[-1]["after"]["seq"]
        (folder / "mailbox" / f"act_{next_seq:06d}.txt").write_text("extra", encoding="ascii")
    elif fault == "missing_model":
        write_rows(folder / "driver_io.jsonl", calls * 2)
    elif fault == "verdict":
        result["judge_checks"]["from_node"] = "another_node"
    elif fault == "seed_hash":
        manifest["seed_save_sha256"] = "a" * 64
    elif fault == "goal_hash":
        manifest["goal_sha256"] = "a" * 64
    write_rows(folder / "turns.jsonl", turns)
    write_json(folder / "manifest.json", manifest)
    write_json(folder / "result.json", result)
    report = discovery.discover(folder.parent, [folder.name], 2 if fault == "wrong_build" else 1)
    assert not report["candidates"]
    assert reason in report["rejected"][0]["reason"]
