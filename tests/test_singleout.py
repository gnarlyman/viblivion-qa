import json
from types import SimpleNamespace

import pytest

from tools import kvatch_singleout
from vibqa.play import singleout

LEAD, MATE = "FF00209B", "FF00209C"
LOW, HIGH = [-433, -365, 3007], [-359, -359, 4275]
CELL = "0x0001D0C8"


def actor(ref, pos, **kwargs):
    return dict({"ft": 36, "ref": ref, "pos": pos, "dead": 0, "hostile": 1, "act": -1}, **kwargs)


def obs(pos, *actors, cell=CELL):
    return dict(pos=pos, nearby=list(actors), cell_id=cell, cflags=1, mode=1)


def step(b, a, kind="walk"):
    return {"before": b, "after": a, "action": {"type": kind}}


def session(*turns):
    world = SimpleNamespace(
        interior_link=lambda c, r: ("Portal", LOW, HIGH) if r == "000C529F" else None,
        door_link=lambda r: "000C6C2F",
        exits=lambda *args: [{"ref": "0001D11A", "destination_ref": "0001D127", "approach": [0, 0, 0]}],
    )
    return SimpleNamespace(turns=list(turns), world=world, name_of=lambda r, b: "Scamp")


def test_motion_of_the_foe_not_player_and_missing_samples():
    b = obs([0, 0, 0], actor(LEAD, [800, 0, 0]), actor(MATE, [900, 0, 0]))
    a = obs([400, 0, 0], actor(LEAD, [800, 0, 0], los=1), actor(MATE, [860, 0, 0]))
    s = session(step(b, a))
    foes = singleout.roster(s, a)
    assert foes[LEAD]["state"] == "noticed"
    assert foes[MATE]["state"] == "pursuing"
    a["nearby"].pop()
    assert not singleout.roster(s, a)[MATE]["seen"]
    a["nearby"].append(actor(MATE, [860, 0, 0], dead=1))
    assert MATE not in singleout.roster(s, a)
    s.attempt = 1
    assert not singleout.roster(s, obs([0, 0, 0]))


def test_groups_are_direct_and_distinguish_disconnected_floors():
    s = session()
    a = obs([0, 0, 0], actor(LEAD, [600, 0, 0], hostile=0), actor(MATE, [1500, 0, 0], hostile=0),
            actor("FF000099", [2400, 0, 0], hostile=0), actor("FF000098", [600, 0, 500], hostile=0))
    result = singleout.assess(s, a, LEAD)
    assert result["state"] == "PROBE"
    assert result["foes"][LEAD]["mates"] == [MATE]
    assert "FF000098" not in result["risk"]
    s.name_of = lambda r, b: "Ilend Vonius"
    assert not singleout.roster(s, a)


def test_ranged_threat_across_floors_prevents_committing():
    a = obs([0, 0, 0], actor(LEAD, [100, 0, 0]), actor(MATE, [0, 0, 700], strat=2, los=1))
    result = singleout.assess(session(), a, LEAD)
    assert result["foes"][LEAD]["state"] == "engaged"
    assert result["foes"][MATE]["state"] == "noticed"
    assert result["state"] == "HOLD"
    a["nearby"].pop()
    assert singleout.assess(session(), a, LEAD)["state"] == "FIGHT"


def test_short_exterior_ramp_counts_even_when_above_level():
    s = SimpleNamespace()
    s.nav = SimpleNamespace(anchored_route=lambda p, q: [[200, 0, 100], q])
    a = dict(obs([0, 0, 0], actor(LEAD, [100, 0, 0]), actor(MATE, [400, 0, 200])), cflags=16)
    assert singleout.assess(s, a, LEAD)["risk"] == [MATE]
    s.nav.anchored_route = lambda p, q: [[2000, 0, 100], q]
    assert not singleout.assess(s, a, LEAD)["risk"]


@pytest.mark.parametrize("direction, expected", [(1, "HOLD"), (-1, "PULL")])
def test_c51_only_backtrack_if_it_takes_us_away_from_the_pursuer(direction, expected):
    from vibqa.play.navgrid import NavGrid

    # At 2054 a visible Runt is already approaching. Both possible retreats
    # end over 1500 from it, but only one walks away from it.
    b = dict(obs([150 * direction, 0, 0], actor(MATE, [2100, 0, 0], los=1)), cflags=16)
    a = dict(obs([0, 0, 0], actor(LEAD, [-1000, 0, 0]), actor(MATE, [2054, 0, 0], los=1)), cflags=16)
    grid = NavGrid(pts=[(-160, 0, 0), (160, 0, 0)], adj=[[1], [0]])
    result = singleout.assess(SimpleNamespace(nav=grid, turns=[step(b, a)]), a, LEAD)
    assert result["foes"][MATE]["closing"] and MATE in result["risk"]
    assert result["state"] == expected


def test_c47_arrival_watch_zone_and_shaft_guard():
    b = dict(obs(LOW), target={"form_type": 24, "ref": "0x000C529F"})
    a = obs(HIGH, actor(LEAD, [699, -128, 4272], act=3), actor(MATE, [-284, 636, 5232], hostile=0))
    s = session(step(b, a, "activate"))
    s.nav = SimpleNamespace(pts=[HIGH, a["nearby"][0]["pos"], a["nearby"][1]["pos"]],
                            adj=[[1], [0, 2], [1]])
    first = singleout.assess(s, a, LEAD)
    assert first["state"] == "PULL"
    assert first["risk"] == [MATE] and not first["foes"][LEAD]["mates"]
    assert first["anchor"]["walk"] == 0
    assert (first["anchor"]["used"], first["anchor"]["door"]) == ("000C529F", "000C6C2F")
    assert first["anchors"][1]["past_door"]
    far = dict(a, pos=[-480, -480, 4275])
    s.turns.append(step(a, far))
    later = singleout.assess(s, far, LEAD)
    assert later["anchors"][0]["blocked"] == "shaft"
    assert later["anchor"] is None


@pytest.mark.parametrize("change", ["walk", "unpaired", "other_attempt", "bad_landing"])
def test_reject_spurious_teleports(change):
    b = dict(obs(LOW), target={"form_type": 24, "ref": "000C529F"})
    a = obs(HIGH, actor(LEAD, [699, -128, 4272]))
    s = session(step(b, a, "activate"))
    if change == "walk":
        s.turns[0]["action"]["type"] = "walk"
    elif change == "unpaired":
        b["target"]["ref"] = "12345678"
    elif change == "other_attempt":
        s.attempt = 1
    else:
        a["pos"] = [-1000, -1000, 4275]
    assert not singleout.assess(s, a, LEAD)["anchors"]


def test_cross_cell_walk_uses_last_landing_visit_and_excludes_jump():
    b = dict(obs(LOW, cell="0x00000001"), target={"form_type": 24, "ref": "0001D127"})
    a = obs([0, 0, 0], actor(LEAD, [450, 0, 0]), actor(MATE, [1000, 0, 0], hostile=0))
    s = session(step(b, a, "activate"))
    assert singleout.assess(s, a, LEAD)["state"] == "CROSS"
    walk = dict(a, pos=[0, 160, 0])
    out = dict(a, pos=[120, 160, 0])
    s.turns.extend([step(a, walk), step(walk, a), step(a, walk), step(walk, out)])
    r = singleout.assess(s, out, LEAD)
    assert r["state"] == "PULL" and r["anchor"]["walk"] == 280
    assert r["anchor"]["door"] == "0001D11A"


def test_replay_preserves_tick_zero_and_first_partner_even_after_switch(tmp_path):
    first = obs([0, 0, 0], actor(LEAD, [600, 0, 0]))
    second = obs([0, 0, 0], *first["nearby"], actor(MATE, [600, 200, 0], act=3))
    trace = [{"seq": 1, "opp": LEAD, "k": "chase"}, {"seq": 2, "opp": MATE, "k": "kite"},
             {"end": "killed", "ref": LEAD}, {"end": "stuck", "ref": MATE}]
    turns = [dict(step(first, first), seq=0, turn=4), dict(step(second, first), seq=2, turn=7),
             dict(seq=None, turn=6), dict(step(first, second), seq=1, turn=5)]
    for filename, rows in (("turns", turns), ("duel_trace", trace)):
        (tmp_path / f"{filename}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    result = kvatch_singleout.replay(tmp_path, {}, set())
    d = result["duels"][0]
    assert result["zero_ticks"] == 1
    assert d["start"]["state"] == "SOLO" and MATE not in d["start"]["foes"]
    assert d["partner"]["partner"] == MATE and d["partner"]["tick"] == 1
    assert d["pursuits"][MATE]["tick"] == 1
    assert d["kite"]["turn"] == 7


def test_only_cancelled_tail_tick_can_be_missing(tmp_path):
    trace = [{"seq": 1, "opp": LEAD, "k": "chase"}, {"seq": 2, "opp": LEAD, "k": "chase"}]
    b = obs([0, 0, 0], actor(LEAD, [600, 0, 0]))
    (tmp_path / "turns.jsonl").write_text(
        "".join(json.dumps(dict(step(b, b), seq=i, turn=i)) + "\n" for i in range(2))
    )
    path = tmp_path / "duel_trace.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in trace))
    result = kvatch_singleout.replay(tmp_path, {}, set())
    assert result["duels"][0]["missing_final_seq"] == 2
    with path.open("a") as handle:
        handle.write(json.dumps({"end": "killed", "ref": LEAD}))
    with pytest.raises(ValueError, match="missing 1"):
        kvatch_singleout.replay(tmp_path, {}, set())
