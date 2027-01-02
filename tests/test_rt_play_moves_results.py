"""Movement consumers distinguish route evidence from interruptions."""

from vibqa.play import navguide
from vibqa.play.combat.movement import WalkResult
from vibqa.play.results import ActionCause as Cause
from vibqa.play.results import ActionResult
from vibqa.play.results import ActionStatus as Status


def test_route_failure_without_a_legacy_label_and_verified_progress():
    for met in (False, True):
        outcome = WalkResult.read(ActionResult(Status.FAILED, Cause.NO_ROUTE, goal_met=met))
        assert outcome.wedged is not met
        assert outcome.stranded is not met
        assert outcome.failed_approach is not met
        assert outcome.try_next_seat is not met


def test_hazards_end_trips_and_menus_also_interrupt_navigation():
    menu = ActionResult(Status.INTERRUPTED, Cause.MENU)
    assert WalkResult.read(menu).ends_trip
    assert menu in navguide.CUT
    assert "menu_opened" in navguide.CUT
    hazard = ActionResult(Status.INTERRUPTED, Cause.HAZARD)
    assert WalkResult.read(hazard).ends_trip
    assert hazard not in navguide.CUT


def test_timeout_can_count_as_following_but_does_not_reach_a_plant():
    result = WalkResult.read(ActionResult(Status.FAILED, Cause.TIME))
    assert result.followed and result.failed_approach and result.stranded
    assert not result.wedged and not result.try_next_seat


def test_specific_walk_evidence_survives_conversion():
    blocked = WalkResult.read({"outcome": "motion_blocked"})
    repeated = WalkResult.read(ActionResult.from_legacy("go_to", {"outcome": "same_blocked_route"}))
    assert blocked.receipt.cause == repeated.receipt.cause == Cause.NO_ROUTE
    assert blocked.wedged and not blocked.failed_approach
    assert not repeated.wedged and repeated.failed_approach


def test_refresh_survey_reuses_cached_hits_during_combat(monkeypatch):
    from types import SimpleNamespace

    from vibqa.play import skills, vision

    calls = []
    monkeypatch.setattr(vision, "survey", lambda *a, **k: calls.append(a) or [])
    monkeypatch.setattr(skills, "_hostiles", lambda *a, **k: ["02013423"])
    session = SimpleNamespace(
        cur={"cell_id": "0x0000F321"},
        survey_cell="0x0000F321",
        survey_query="Battlehorn Castle",
        survey=[{"i": 0, "name": "Door", "type": "DOOR", "static": True, "can_approach": False}],
        world=SimpleNamespace(same_space=lambda a, b: True),
    )
    visible = {}
    vision.refresh_survey(session, visible)
    assert not calls
    assert visible["survey_query"] == "Battlehorn Castle"
    assert len(visible["survey"]) == 1


def test_pilot_moves_filters_in_world_refusal(monkeypatch):
    from types import SimpleNamespace

    from vibqa.rt_play import moves as M
    from vibqa.rt_play import pilot as rt_pilot

    p = object.__new__(rt_pilot.RtPilot)
    p.plan = None
    p._sought = None
    p._stands_for = {}
    p._trades = set()
    p._strikes = {}
    p._pages = 0
    p._left = None
    p._wish = None
    p._sent = (None, "")
    p._asked = (0, "")
    p.planning = None
    p.lately = []
    p.quarantine = SimpleNamespace(remaining=lambda *a: 0)
    p._stage = lambda: "s"
    p._settle = lambda seen: None
    p._sent_on = lambda: None
    p._waits = lambda: False
    p._leads_on = lambda: ()
    p._foes = lambda: True
    p._news_to_come = lambda seen: False
    p._heard_out = lambda ref: False
    p._used_up = lambda *a, **k: (False, ())
    p._what = lambda row, seen: row.same
    p._move_key = lambda row, seen, stage: (row.action["type"], str(row.action.get("ref") or ""), stage)
    p._idle = lambda: None
    p.session = SimpleNamespace(
        cur={"mode": 1, "cell_id": "0x0000F321", "pos": [0.0, 0.0, 0.0], "nearby": []},
        in_world_refusal=lambda act: {"outcome": "refused"} if act.get("type") == "retreat" else None,
        world=None,
    )
    monkeypatch.setattr(
        M,
        "listed",
        lambda *a, **k: [
            M.Move("retreat", "Leave", {"type": "retreat", "ref": "02013423"}, "here"),
            M.Move("fight", "Fight", {"type": "attack", "ref": "02013423"}, "here"),
        ],
    )
    monkeypatch.setattr(rt_pilot.talk, "people", lambda s: ())
    monkeypatch.setattr(rt_pilot.care, "no_heal_now", lambda s: None)
    monkeypatch.setattr(rt_pilot.levers, "doors_off", lambda s: ())
    monkeypatch.setattr(rt_pilot.loot, "emptied", lambda s: ())
    monkeypatch.setattr(rt_pilot.companions, "turned", lambda s, c: ())
    rows = p._moves({"mode": "game"}, lambda act: act)
    assert [r.action["type"] for r in rows] == ["attack"]


def test_inert_activator_excluded_from_moves_and_lock_hint():
    from vibqa.rt_play import moves as M

    inert = {"ref": "000405A4", "type": "ACTI", "name": "Metal Gate", "dist": 120, "inert": True}
    assert M._thing(inert, None) == []
    seen = {"target": {**inert, "lock_prompt": "Hard"}}
    assert M._lock(seen) == ""


def test_unlootable_corpse_refs_respects_foe_forbids(monkeypatch):
    from types import SimpleNamespace

    from vibqa.rt_play import moves as M

    session = SimpleNamespace(cur={"nearby": []})
    rows = [
        {"ref": "00012345", "dead": True},
        {"ref": "00067890", "dead": True},
    ]
    monkeypatch.setattr(M, "ui_memory", lambda _s: SimpleNamespace(unsaved={}))
    monkeypatch.setattr(M.loot, "corpse_unlootable", None, raising=False)
    monkeypatch.setattr(M.loot, "foe_forbids", None, raising=False)
    assert M.unlootable_corpse_refs(session, rows) == set()

    monkeypatch.setattr(
        M.loot,
        "foe_forbids",
        lambda s, ref: s is session and ref == "00012345",
        raising=False,
    )
    assert M.unlootable_corpse_refs(session, rows) == {"00012345"}
