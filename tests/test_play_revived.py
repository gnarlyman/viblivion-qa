"""People whom a quest brings back to life again and again: she waits until they stand."""

from __future__ import annotations

import struct
from types import SimpleNamespace

import pytest

from vibqa.play import esm_names as E
from vibqa.play import revived, skills, talk, v3, whereabouts
from vibqa.rt_play.pilot import RtPilot

ALTHEL, FANATIC = "00016823", "00016824"


def _raw(ref, dist=700.0, dead=0):
    return {"ref": f"0x{ref}", "base": "0x00010001", "ft": 35, "pos": [dist, 0.0, 0.0], "dead": dead}


def _session(*nearby, scene=()):
    """`scene`: what becomes of the first one at each look, as (distance, dead)."""
    s = SimpleNamespace(cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": list(nearby)},
                        revived=frozenset({ALTHEL}), name_of=lambda ref, base: "Althel's Ghost")
    looks = iter(scene)

    def step(action, kind, frames=0):
        assert action["type"] == "wait"
        run.frames += revived.LOOK
        if after := next(looks, None):
            s.cur = {**s.cur, "nearby": [_raw(ALTHEL, *after)]}

    run = SimpleNamespace(steps=0, frames=0, step=step)
    return s, run


@pytest.fixture(autouse=True)
def walks(monkeypatch):
    gone = []
    monkeypatch.setattr(
        skills, "travel", lambda session, pos, **k: gone.append(pos) or {"steps": 1, "frames": 9})
    monkeypatch.setattr(skills, "_hostiles", lambda obs, near: [])
    return gone


def test_those_whom_a_script_resurrects_are_found_by_their_editor_name(monkeypatch):
    def sub(tag, data):
        return tag + struct.pack("<H", len(data)) + data

    script = sub(b"SCTX", b"begin gamemode\r\n  AlthelRef.resurrect 1\r\n  ; OtherRef.resurrect\r\nend\0")
    people = {0x16823: b"AlthelRef\0", 0x16824: b"OtherRef\0"}
    monkeypatch.setattr(E, "records", lambda paths, kinds: [(b"SCPT", 1, script)])
    monkeypatch.setattr(E, "placed", lambda paths, kinds: [
        (b"ACHR", 0, ref, 0, 0, lambda name=name: sub(b"EDID", name)) for ref, name in people.items()])
    assert revived._load.__wrapped__((), "") == {ALTHEL}


def test_she_walks_to_the_body_and_waits_until_they_stand(walks):
    s, run = _session(_raw(ALTHEL, dead=1), scene=[(700.0, 1), (9000.0, 0), (1200.0, 0)])
    assert revived.await_(s, ALTHEL, run)
    assert walks == [[700.0, 0.0, 0.0]] and revived.stands(s, ALTHEL)


def test_one_in_the_wings_is_waited_for_and_not_walked_to(walks):
    s, run = _session(_raw(ALTHEL, 9000.0), scene=[(9000.0, 0), (1200.0, 0)])
    assert revived.await_(s, ALTHEL, run) and not walks


def test_the_wait_ends(walks):
    s, run = _session(_raw(ALTHEL, dead=1))
    assert not revived.await_(s, ALTHEL, run)
    assert revived.WAIT <= run.frames <= revived.WAIT + revived.LOOK + 9


def test_an_enemy_ends_the_wait(monkeypatch):
    s, run = _session(_raw(ALTHEL, dead=1))
    monkeypatch.setattr(skills, "_hostiles", lambda obs, near: [{"ref": FANATIC}])
    assert not revived.await_(s, ALTHEL, run) and run.frames < revived.LOOK


@pytest.mark.parametrize("raw", [_raw(ALTHEL, dead=1), _raw(ALTHEL, 9000.0)])
def test_they_can_be_asked_by_name_while_dead_or_in_the_wings(raw):
    s, _ = _session(raw, _raw(FANATIC, 300.0))
    view = {"mode": "game", "nearby": [{"ref": FANATIC, "type": "NPC_", "name": "Fanatic"}]}
    if raw["dead"]:
        view["nearby"].append({"ref": ALTHEL, "type": "NPC_", "name": "Althel's Ghost", "dead": True})
    revived.show(s, view)
    assert RtPilot._near(view, "althel's ghost")["ref"] == ALTHEL
    assert ALTHEL in v3.nearby_refs(view) and len(view["nearby"]) == 2


def test_whoever_nobody_raises_stays_dead():
    s, _ = _session(_raw(FANATIC, dead=1))
    view = {"mode": "game", "nearby": [{"ref": FANATIC, "type": "NPC_", "name": "Fanatic", "dead": True}]}
    revived.show(s, view)
    assert RtPilot._near(view, "Fanatic") is None


def test_only_those_who_stay_dead_are_all_dead(monkeypatch):
    s, _ = _session()
    s.world = SimpleNamespace(people_called=lambda name: [int(ALTHEL if "Althel" in name else FANATIC, 16)])
    monkeypatch.setattr(whereabouts, "_bodies", lambda session: {int(ALTHEL, 16), int(FANATIC, 16)})
    monkeypatch.setattr(whereabouts, "world_memory", lambda session: SimpleNamespace(last_save=None))
    assert whereabouts.all_dead(s, "Fanatic") and not whereabouts.all_dead(s, "Althel's Ghost")


def test_if_they_do_not_stand_in_time_she_hears_how_to_meet_them(monkeypatch):
    s, _ = _session(_raw(ALTHEL, dead=1))
    waited = []
    monkeypatch.setattr(revived, "await_", lambda session, ref, run: waited.append(ref) or False)
    out = talk.ask(s, ALTHEL)
    assert waited == [ALTHEL] and out["outcome"] == "already_dead" and "back to life" in out["hint"]
