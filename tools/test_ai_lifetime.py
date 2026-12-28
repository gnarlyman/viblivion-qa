"""Save ancestry determines progress. A recorded retry separately carries its loss."""

from __future__ import annotations

import json
import lzma
from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vibqa.config import DEFAULT_REPO_ROOT
from vibqa.play import records
from vibqa.web.ai import register_ai_routes
from vibqa.web.ai_lifetime import lifetime

DIGEST = "a" * 64


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj) + "\n", encoding="utf-8")


def log(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = b"".join(json.dumps(row).encode() + b"\n" for row in rows)
    path.write_bytes(lzma.compress(raw) if path.suffix == ".xz" else raw)


def save(root, sid, parent, turn=1):
    nid = f"{sid}_t{turn:05d}"
    write(
        root / "_nodes" / nid / "node.json",
        {
            "node_id": nid,
            "session_id": sid,
            "parent": parent,
            "turn": turn,
            "save_sha256": DIGEST,
            "advancement": {"level": turn, "skills": {"Blade": 10 + turn}},
            "cell_id": turn,
        },
    )
    return nid


def session(root, sid, start, ms, reason="stopped", checkpoint=None, digest=DIGEST, **options):
    d = root / sid
    write(
        d / "manifest.json",
        {
            "from_node": start,
            "seed_save_sha256": digest if start else None,
            "options": options,
            "build": {"id": 398},
        },
    )
    write(d / "status.json", {"t_ms": ms, "checkpoint_id": checkpoint, "turn": 1})
    if reason:
        write(
            d / "result.json",
            {
                "nodes": [{"node_id": checkpoint}] if checkpoint else [],
                "stop_reason": reason,
                "virtual_ms": ms,
                "model_turns": 3,
                "wall_s": 5,
                "cost_usd": 1,
                "tokens": {"input": 22, "output": 5},
            },
        )
    return d


def test_fork_cuts_ancestor_at_first_save_status_and_skips_later_death(tmp_path):
    root = tmp_path / "ai_sessions"
    early = save(root, "base", "new_game:base")
    late = save(root, "base", early, 2)
    parent = session(root, "base", None, 999, "dead", late)
    log(
        parent / "status.jsonl.xz",
        [
            {
                "checkpoint_id": early,
                "t_ms": 100,
                "turn": 2,
                "cost_usd": 0.5,
                "wall_s": 3,
                "tokens": {"input": 5, "output": 1},
            },
            {"checkpoint_id": early, "t_ms": 200, "turn": 7},
            {"checkpoint_id": late, "t_ms": 700, "turn": 8},
        ],
    )
    session(root, "other", early, 9000, "dead")
    log(root / "_nodes" / early / "loads.jsonl", [{"session_id": "other"}, {"session_id": "fork"}])
    session(root, "fork", early, 300, checkpoint=save(root, "fork", early))
    app = FastAPI()
    register_ai_routes(app, tmp_path)
    with TestClient(app) as client:
        url = "/api/ai/sessions/fork/lifetime"
        resp = client.get(url)
        assert resp.status_code == 200
        assert client.get(url, headers={"If-None-Match": resp.headers["etag"]}).status_code == 304
        assert client.get("/api/ai/sessions/_nodes/lifetime").status_code == 404
        result = resp.json()
    assert result["total"] == {"time_ms": 400, "turns": 5, "cost": 1.5, "wall_s": 8, "input": 27, "output": 6}
    assert result["history"][1]["shared"]
    assert result["history"][0]["earlier_save"]
    assert result["first_skills"] == {"Blade": 11}
    assert result["saves"] == 2 and result["cells"] == 1
    assert not result["issues"] and not result["survival"]["deaths"]
    assert result["survival"]["current_ms"] == 400


def test_retry_chain_survives_restart_and_then_fork(tmp_path):
    r = tmp_path
    start = save(r, "hero_001", "new_game:hero_001")
    base = session(r, "hero_001", None, 150, "dead", start)
    log(base / "status.jsonl", [{"checkpoint_id": start, "t_ms": 80}])
    session(r, "hero_002", start, 25, "stopped")
    session(r, "hero_003", start, 70, "dead")
    end = save(r, "hero_004", start)
    last = session(r, "hero_004", start, 400, checkpoint=end)
    log(last / "status.jsonl", [{"checkpoint_id": end, "t_ms": 120}])
    losses = [
        {"session": sid, "reason": "dead", "place": "Cave", "level": 5, "foes": {"Rat": 2}}
        for sid in ("hero_001", "hero_003")
    ]
    sessions = []
    states = []
    for i, action in enumerate(("retry", "halt", "retry", "halt"), 1):
        sessions.append(
            {"session": f"hero_{i:03d}", "what": action, "ended": True, "from": start if i > 1 else None}
        )
        states.append({"node": start if i < 4 else end, "sessions": sessions.copy(), "losses": losses})
    log(r / "_careers" / "hero" / "career.jsonl", states)
    states[-1]["forked_from"] = {"career": "hero", "node": end}
    branch = session(r, "daughter_001", end, 30, reason=None)
    log(
        r / "_careers" / "daughter" / "career.jsonl",
        [dict(states[-1], sessions=sessions + [{"session": "daughter_001", "from": end}])],
    )
    result = lifetime(branch)
    assert result["history"][-1]["forked_from"] == "hero"
    assert [s["sid"] for s in result["history"]] == ["hero_001", "hero_004", "daughter_001"]
    assert result["total"]["time_ms"] == 230
    assert "cost" not in result["total"]
    survival = result["survival"]
    assert [death["sid"] for death in survival["deaths"]] == ["hero_001", "hero_003"]
    assert survival["deaths"][0]["foes"] == {"Rat": 2}
    assert survival["places"] == [("Cave", 2)]
    assert survival["current_ms"] == survival["longest_ms"] == 150
    assert survival["average_ms"] == 70
    sibling = session(r, "sibling_001", start, 100, reason=None)
    log(
        r / "_careers" / "sibling" / "career.jsonl",
        [dict(states[-1], sessions=sessions + [{"session": "sibling_001", "from": start}])],
    )
    assert not lifetime(sibling)["survival"]["deaths"]


@pytest.mark.parametrize("reason", ["error", "stalled", "load_menu", "stopped", "crash"])
def test_non_deaths(tmp_path, reason):
    assert lifetime(session(tmp_path, "play", None, 100, reason))["survival"]["deaths"] == []


def test_rt_play_requires_actual_retry(tmp_path):
    r = tmp_path
    start = save(r, "rt_01", "new_game:rt_01")
    base = session(r, "rt_01", None, 100, "dead", start)
    log(base / "status.jsonl", [{"checkpoint_id": start, "t_ms": 30}])
    losses = [{"session": "rt_01", "reason": "dead"}]
    log(r / "_lives" / "rt" / "career.jsonl", [{"losses": losses}])
    d = session(r, "rt_02", start, 80, career={"again": True, "losses": losses})
    assert len(lifetime(d)["survival"]["deaths"]) == 1
    branch = session(r, "rt_03", start, 80, career={"again": False, "losses": losses})
    assert lifetime(branch)["survival"]["deaths"] == []


def test_missing_timing_and_digest_mismatch_never_substitute_full_run(tmp_path):
    start = save(tmp_path, "first", "new_game:first")
    session(tmp_path, "first", None, 900, "dead", start)
    for digest in (DIGEST, "b" * 64):
        d = session(tmp_path, "next", start, 150, digest=digest)
        result = lifetime(d)
        assert result["issues"] and not result["survival"]["complete"]
        assert result["survival"]["deaths"] == []
        assert result["total"]["time_ms"] == 150
        assert len(result["history"]) == (2 if digest == DIGEST else 1)


def test_long_session_without_recursion_or_truncation(tmp_path):
    tip = "new_game:long"
    for i in range(1, 101):
        tip = save(tmp_path, "long", tip, i)
    d = session(tmp_path, "long", None, 100, checkpoint=tip)
    assert lifetime(d)["saves"] == 100


def test_counter_name_search_allows_a_long_custom_class():
    path = DEFAULT_REPO_ROOT / "docs" / "issues" / "G-108" / "sanctum.ess"
    save = records.parse_ess(path)
    player = next(rec for rec in save.change_records if rec.form_id == 0x14)
    expected = records._saved_counters(player, save)
    assert expected
    longer = replace(player, data=player.data + bytes(134))
    assert records._saved_counters(longer, save) == expected
