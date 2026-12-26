"""The situation model on the last steps of the game, for the page that watches a session (AI-775)."""

from __future__ import annotations

import json
from pathlib import Path

from vibqa.play import immunity
from vibqa.play.situation_v1 import watch

NAMES = {"0003DB27": "Bandit", "0000AAAA": "Wood Door"}


def _actor(ref: int, y: float, **more):
    return {"ref": f"0x{ref:08X}", "base": "0x0003DB27", "ft": 35, "pos": [0.0, y, 0.0], "dead": 0,
            "hostile": 0, "hp": 40.0, "hp_base": 40.0, **more}


def _step(frame: int, *near, **more):
    return {"world_frame": frame, "cell_id": "0x00003156", "cflags": 0, "mode": 1, "pos": [0.0, 0.0, 0.0],
            "rot": [0.0, 0.0], "hp": 90.0, "mp": 50.0, "fatigue": 100.0, "nearby": list(near),
            "body": {"weapon_out": 1}, **more}


def _look(*rows, last=None):
    return watch.look(list(rows), last or {}, lambda ref, base: NAMES.get(base))


def test_in_the_middle_of_a_fight_it_shows_where_the_enemy_is_now():
    rows = [_step(60 + 10 * k, _actor(0xAA, 500.0 - 50.0 * k, hostile=1, hp=40.0 - k)) for k in range(8)]
    seen = _look(*rows)
    (foe,) = seen["belief"]["hostiles"]
    assert (foe["name"], foe["dist"], foe["bearing_deg"], foe["hp"]) == ("Bandit", 150.0, 0.0, 33.0)
    assert foe["intent"] == "approach" and foe["closing_ups"] == 300.0
    assert seen["belief"]["combat_geometry"]["in_reach_now"] == 1
    assert seen["exchange"]["focus_order"] == ["000000AA"] and seen["exchange"]["ttk_p50_s"] < 30
    assert seen["now"]["pos"] == [0.0, 0.0, 0.0] and seen["now"]["body"]["weapon_out"]


def test_no_crowd_hides_an_enemy_and_those_who_have_not_noticed_her_are_told_apart():
    crowd = [_actor(n, 10.0 * n) for n in range(1, 30)]
    foes = [_actor(0xAA, 900.0, hostile=1), _actor(0xBB, 1500.0, unaware=1),
            _actor(0xCC, 50.0, hostile=1, dead=1)]
    seen = _look(_step(60, *crowd, *foes))
    assert [h["ref"] for h in seen["belief"]["hostiles"]] == ["000000AA"]
    unaware = [(row["ref"], row["name"], row["dist"]) for row in seen["unaware"]]
    assert unaware == [("000000BB", "Bandit", 1500)]


def test_a_menu_shows_nobody_so_the_step_before_it_counts():
    fight = _step(60, _actor(0xAA, 100.0, hostile=1))
    menu = {**_step(61), "mode": 2, "top_menu": 1002}
    seen = _look(fight, menu, last={"mode": "game", "cell": "00003156", "menu": None})
    assert len(seen["belief"]["hostiles"]) == 1 and seen["now"]["mode"] == "menu"
    assert _look(menu) is None


def test_another_place_or_an_earlier_save_is_not_a_part_of_it():
    before = _step(9000, _actor(0xAA, 100.0, hostile=1))
    for now in (_step(60, _actor(0xBB, 200.0)), _step(9060, _actor(0xBB, 200.0), cell_id="0x00000777")):
        assert _look(before, now)["belief"]["hostiles"] == []


def test_a_foe_her_weapons_do_not_hurt_is_not_to_be_fought():
    last = {"nearby": [{"ref": "000000AA", "hurt_by": f"{immunity.ONLY}: {immunity.NONE}"}]}
    row = _step(60, _actor(0xAA, 300.0, hostile=1, hp=1.0))
    assert _look(row)["exchange"]["recommendation"] == "commit"
    assert _look(row, last=last)["exchange"]["recommendation"] == "disengage"


def test_cover_and_doors_are_seen_from_where_she_stands():
    door = {"ref": "0x00000DDD", "base": "0x0000AAAA", "ft": 24, "pos": [300.0, 0.0, 0.0]}
    last = {"cover_candidates": [{"point": [0.0, -200.0, 0.0], "bearing_deg": 5.0, "route_distance": 999.0}]}
    seen = _look(_step(60, _actor(0xAA, 300.0, hostile=1), door), last=last)
    spots = {s["kind"]: (s["dist"], abs(s["bearing_deg"])) for s in seen["belief"]["tactical_spots"]}
    assert spots == {"cover": (200.0, 180.0), "doorway": (300.0, 90.0)}
    assert _look(_step(60, door), last=last)["belief"]["tactical_spots"] == []


def test_steps_are_read_from_the_end_of_the_file(tmp_path: Path, monkeypatch):
    path = tmp_path / "turns.jsonl"
    lines = [json.dumps({"turn": k, "after": _step(60 * k)}) for k in range(50)]
    path.write_text("\n".join(lines) + "\n" + lines[0][:40], encoding="utf-8")  # the last is being written
    assert [r["world_frame"] for r in watch.steps(path)] == [60 * k for k in range(50)]
    monkeypatch.setattr(watch, "TAIL", 3 * len(lines[-1]))
    assert [r["world_frame"] for r in watch.steps(path)] == [60 * k for k in (48, 49)]
    assert watch.steps(tmp_path / "none") == []
