"""Senses v2 (spec section 14): nearby, go_to, the ESM name index, and a fake-game go_to session."""

from __future__ import annotations

import json
import math
import struct
import zlib
from pathlib import Path
from typing import Any

import pytest

from tests.test_play_session import PRIV, FakeGame, _lines, _session, env  # noqa: F401
from vibqa.play import protocol as P
from vibqa.play import skills
from vibqa.play.drivers import MockDriver
from vibqa.play.esm_names import build_index

DOOR = PRIV["door_ref"]


def _obs(pos: list[float], yaw_deg: float, nearby: list[dict[str, Any]], **kw: Any) -> dict[str, Any]:
    return {"mode": 1, "pos": pos, "rot": [0.0, math.radians(yaw_deg)], "nearby": nearby, **kw}


def test_bearing_convention_matches_movement() -> None:
    # Yaw 0 faces +y (T5_b: yaw -0.04 rad moved +y and slightly -x); positive bearing is to the right.
    assert P.bearing_deg([0, 0, 0], 0.0, [0, 100, 0]) == pytest.approx(0.0)
    assert P.bearing_deg([0, 0, 0], 0.0, [100, 0, 0]) == pytest.approx(90.0)
    assert P.bearing_deg([0, 0, 0], 90.0, [0, 100, 0]) == pytest.approx(-90.0)
    assert abs(P.bearing_deg([0, 0, 0], 0.0, [0, -100, 0])) == pytest.approx(180.0)


def test_nearby_lists_live_creatures_farther_out() -> None:
    """H-196: the next live fish waited 3,939 units off, past the 2000 radius, with `hostile` 0 (set only
    once a creature is aware of the player). Live creatures and hostile people are listed to 4000."""
    fish = {"ref": "0xFF000801", "base": "0x0000A0C4", "ft": 36, "pos": [0, 3900, -50], "hostile": 0}
    dead = {**fish, "ref": "0xFF000901", "pos": [0, 3000, -50], "dead": 1}
    bandit = {"ref": "0x00012345", "base": "0x00000AAB", "ft": 35, "pos": [3500, 0, 0], "hostile": 1}
    villager = {**bandit, "ref": "0x00012346", "pos": [-3500, 0, 0], "hostile": 0}
    far_door = {"ref": "0x" + DOOR, "base": "0x000253B0", "ft": 24, "pos": [0, -3000, 0]}
    obs = _obs([0, 0, 0], 0.0, [fish, dead, bandit, villager, far_door])
    refs = [n["ref"] for n in P.nearby_of(obs, lambda r, b: "x")]
    assert refs == ["00012345", "FF000801"]  # the live fish and the hostile person; not the dead, the
    # friendly person or the door, which stay within 2000
    beyond = _obs([0, 0, 0], 0.0, [{**fish, "pos": [0, 4100, 0]}])
    assert P.nearby_of(beyond, lambda r, b: "x") == []


def test_target_says_whether_an_actor_is_alive() -> None:
    """Every actor shown to the model carries `dead`: nearby entries did; the crosshair target now does too,
    from the same ref's nearby entry. Objects (a door) carry none."""
    fish = {"ref": "0xFF000901", "base": "0x0000A0C4", "ft": 36, "pos": [0, 80, -20], "dead": 1}
    door = {"ref": "0x" + DOOR, "base": "0x000253B0", "ft": 24, "pos": [0, 90, 0]}
    obs = _obs([0, 0, 0], 0.0, [fish, door])
    obs["mode"] = 1
    obs["target"] = {"ref": "0xFF000901", "base": "0x0000A0C4", "form_type": 36}
    assert P.target_of(obs, {})["dead"] is True
    obs["nearby"] = [{**fish, "dead": 0}, door]
    assert P.target_of(obs, {})["dead"] is False
    obs["target"] = {"ref": "0x" + DOOR, "base": "0x000253B0", "form_type": 24}
    assert "dead" not in P.target_of(obs, {})


def test_nearby_lists_doors_first_names_and_drops_unnamed_items() -> None:
    items = [
        {"ref": f"0x0000{i:04X}", "base": "0x00000AAA", "ft": 27, "pos": [10.0 * i, 50, 0]}
        for i in range(1, 20)
    ]
    door = {"ref": "0x" + DOOR, "base": "0x000253B0", "ft": 24, "pos": [0, 1500, 20]}
    player = {"ref": "0x00000014", "base": "0x00000007", "ft": 35, "pos": [0, 0, 0]}
    unnamed = {"ref": "0x00009999", "base": "0x00000BBB", "ft": 27, "pos": [1, 1, 0]}
    obs = _obs([0, 0, 0], 0.0, [player, unnamed, *items, door])
    names = {DOOR: "Door to Weye", "00000AAA": "Plate"}
    out = P.nearby_of(obs, lambda r, b: names.get(r) or names.get(b))
    assert len(out) == P.NEARBY_MAX
    refs = [n["ref"] for n in out]
    assert DOOR in refs and "00000014" not in refs and "00009999" not in refs
    d = next(n for n in out if n["ref"] == DOOR)
    assert d == {
        "ref": DOOR,
        "type": "DOOR",
        "name": "Door to Weye",
        "bearing_deg": 0.0,
        "dist": 1500,
        "dz": 20,
        "in_view": True,
    }
    assert [n["dist"] for n in out] == sorted(n["dist"] for n in out)


def test_validate_go_to_only_with_senses_2_and_known_ref() -> None:
    reply = {"action": {"type": "go_to", "ref": DOOR}, "why": "door"}
    with pytest.raises(P.ActionError):
        P.validate_reply(reply)
    assert P.validate_reply(reply, senses=2, nearby_refs={DOOR})["action"] == {"type": "go_to", "ref": DOOR}
    with pytest.raises(P.ActionError, match="not in nearby"):
        P.validate_reply(reply, senses=2, nearby_refs={"00000001"})
    sch = P.reply_schema(2)
    assert "go_to" in sch["properties"]["action"]["properties"]["type"]["enum"]
    assert "go_to" not in P.reply_schema(1)["properties"]["action"]["properties"]["type"]["enum"]


def test_walk_step_turns_then_holds_forward() -> None:
    tf = skills.walk_step(3, 30.0)
    txt = tf.text()
    assert "key_down 0x11" in txt and f"{tf.frames - 1} key_up 0x11" in txt
    assert sum(int(ln.split()[2]) for ln in tf.lines if "mouse_move" in ln) == P.look_counts(30.0, 0)[0]
    assert "key_down 0x11" not in skills.walk_step(3, 120.0).text()  # turn in place first
    for rung in range(len(skills.UNSTUCK)):
        u = skills.unstuck_step(4, rung)
        downs = [ln for ln in u.lines if "key_down" in ln]
        ups = [ln for ln in u.lines if "key_up" in ln]
        assert len(downs) == len(ups) and all(int(ln.split()[0]) < u.frames for ln in u.lines)


# ---- ESM name index on a synthetic master file ----


def _sub(t: bytes, data: bytes) -> bytes:
    return t + struct.pack("<H", len(data)) + data


def _rec(t: bytes, fid: int, data: bytes, *, compress: bool = False) -> bytes:
    flags = 0
    if compress:
        data = struct.pack("<I", len(data)) + zlib.compress(data)
        flags = 0x00040000
    return t + struct.pack("<III", len(data), flags, fid) + b"\0" * 4 + data


def _grp(label: bytes, gtype: int, body: bytes) -> bytes:
    return b"GRUP" + struct.pack("<I", 20 + len(body)) + label + struct.pack("<I", gtype) + b"\0" * 4 + body


def test_esm_index_names_and_door_captions(tmp_path: Path) -> None:
    door_base = _rec(b"DOOR", 0x253B0, _sub(b"FULL", b"Door\0"))
    npc = _rec(b"NPC_", 0x23F2E, _sub(b"FULL", b"Aelwin Merowald\0"), compress=True)
    inside_door = _rec(
        b"REFR",
        0x31412,
        _sub(b"NAME", struct.pack("<I", 0x253B0)) + _sub(b"XTEL", struct.pack("<I", 0x31571) + b"\0" * 24),
    )
    outside_door = _rec(
        b"REFR",
        0x31571,
        _sub(b"NAME", struct.pack("<I", 0x253B0))
        + _sub(b"XTEL", struct.pack("<I", 0x31412) + b"\0" * 24)
        + _sub(b"DATA", struct.pack("<6f", 5000.0, 9000.0, 0, 0, 0, 0)),
    )
    interior = _rec(b"CELL", 0x313B2, _sub(b"FULL", b"Aelwin's House\0"))
    cells = _grp(
        b"CELL",
        0,
        _grp(
            b"\0\0\0\0",
            2,
            _grp(
                b"\0\0\0\0",
                3,
                interior
                + _grp(struct.pack("<I", 0x313B2), 6, _grp(struct.pack("<I", 0x313B2), 9, inside_door)),
            ),
        ),
    )
    persistent = _rec(b"CELL", 0x23777, b"")
    ext = _rec(
        b"CELL", 0x7BC4, _sub(b"XCLC", struct.pack("<ii", 1, 2)) + _sub(b"XCLR", struct.pack("<I", 0x5000))
    )
    world = _rec(b"WRLD", 0x3C, _sub(b"FULL", b"Cyrodiil\0"))
    worlds = _grp(
        b"WRLD",
        0,
        world
        + _grp(
            struct.pack("<I", 0x3C),
            1,
            persistent
            + _grp(struct.pack("<I", 0x23777), 6, _grp(struct.pack("<I", 0x23777), 8, outside_door))
            + _grp(b"\0\0\0\0", 4, _grp(b"\0\0\0\0", 5, ext)),
        ),
    )
    region = _rec(
        b"REGN",
        0x5000,
        _sub(b"RDAT", struct.pack("<IBBH", 4, 0, 30, 0)) + _sub(b"RDMP", b"Weye\0"),
    )
    body = _grp(b"DOOR", 0, door_base) + _grp(b"NPC_", 0, npc) + _grp(b"REGN", 0, region) + cells + worlds
    esm = tmp_path / "Mini.esm"
    esm.write_bytes(_rec(b"TES4", 0, _sub(b"HEDR", b"\0" * 12)) + body)
    idx = build_index(esm)
    assert idx.name_of("00185FE1", "00023F2E") == "Aelwin Merowald"
    assert idx.name_of("00031412", "000253B0") == "Door to Weye"  # exterior: region map name
    assert idx.name_of("00031571", "000253B0") == "Door to Aelwin's House"  # interior: cell name


# ---- fake game with a door at a position ----


class DoorWorld(FakeGame):
    """The door is the activate target when it is within the pick length and nearly straight ahead."""

    door_pos = [400.0, -200.0, -79.0]

    def _target(self) -> dict[str, Any] | None:
        if self.cell != int(PRIV["start_cell"], 16):
            return None
        d = math.dist(self.pos[:2], self.door_pos[:2])
        b = P.bearing_deg(self.pos, math.degrees(self.yaw), self.door_pos)
        if d <= 150.0 and abs(b) <= 8.0:
            return {"ref": "0x" + DOOR, "base": "0x" + PRIV["door_base"], "form_type": 24}
        return None

    def _extra_obs(self) -> dict[str, Any]:
        if self.cell != int(PRIV["start_cell"], 16):
            return {}
        return {
            "nearby": [
                {"ref": "0x" + DOOR, "base": "0x" + PRIV["door_base"], "ft": 24, "pos": self.door_pos},
                {"ref": "0x00000014", "base": "0x00000007", "ft": 35, "pos": list(self.pos)},
            ]
        }


def test_goto_door_bot_exits_with_skill_turns(env: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    import sys

    # The module `_session` was defined in: pytest may import test_play_session under two names in a full run.
    T = sys.modules[_session.__module__]
    monkeypatch.setattr(T, "FakeGame", DoorWorld)
    sess = _session(env, MockDriver("goto_door"), senses=2, symbol_check=lambda _e, **_k: T.FakeSymbols())
    res = sess.run()
    assert res["stop_reason"] == "exited", res
    assert res["verdict"] == "passed", res
    turns = _lines(sess.dir / "turns.jsonl")
    model = [t for t in turns if t["actor"] == "model"]
    assert [t["action"]["type"] for t in model] == ["go_to", "activate"]
    assert model[0]["result"]["stop_reason"] == "arrived"
    skill = [t for t in turns if t["actor"] == "skill"]
    assert skill and all(t["phase"] == "go_to" for t in skill)
    obs0 = model[0]["model_obs"]
    assert obs0["v"] == 2 and obs0["nearby"][0]["name"] == "Door to Weye"
    assert model[1]["model_obs"]["last"]["result"]["outcome"] == "arrived"
    man = json.loads((sess.dir / "manifest.json").read_text(encoding="utf-8"))
    assert man["senses"] == 2 and man["prompt_file"] == "driver_v2.txt"
