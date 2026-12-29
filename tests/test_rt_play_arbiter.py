"""Integration checks at the running pilot boundary, with no game or provider."""

import threading
import time

import pytest

from tests import test_rt_play_life as life
from tests.test_rt_play_pilot_cutover import attempt, setup_vision
from vibqa.play import onward
from vibqa.play.brain import AsyncPlanner, OnwardState, Tier
from vibqa.play.quests.memory import QuestMemory, quest_memory
from vibqa.play.session import PlaySession
from vibqa.play.state import CharState
from vibqa.rt_play import pilot

flying = life.flying


@pytest.mark.parametrize(
    "raw, expected",
    [
        (dict(in_lava=True), {"type": "rejoin_path"}),
        (dict(drowning=True), {"type": "surface"}),
        (dict(body=dict(char_state=CharState.IN_AIR, fall_time=1.5)), {"type": "wait", "ms": 250}),
    ],
)
def test_safety_precedes_continuation_and_model(flying, raw, expected):
    s, p = flying(life._Mind(), life._Planner())
    s.cur.update(raw)
    reply, dec = p.decide({}, 0, "")
    assert reply["action"] == expected
    assert dec["tier"] is Tier.SAFETY
    assert not s.driver.decision.asked and not s.driver.planner.asked


@pytest.mark.parametrize(
    "raw",
    [
        dict(top_menu=1038),
        dict(top_menu=1001),
        dict(top_menu=1013),
        dict(top_menu=5555),
        dict(top_menu=1009, modal=True),
        dict(top_menu=1009, menu_class=1038),
        dict(top_menu=1009, menu_tiles=[dict(n="load_confirm")]),
        dict(top_menu=1009, menu_tiles=[dict(s="Load this game?")]),
        dict(top_menu=1009, LoadMenu=True),
        dict(top_menu=1009, load_confirm=True),
    ],
)
def test_hijack_precedes_onward_even_with_highlighted_yes(flying, raw):
    s, p = flying(life._Mind("pick_0"))
    s.cur.update(mode=2, **raw)
    seen = dict(menu=dict(kind="dialogue", options=[dict(i=0, label="Yes")]))
    reply, dec = p.decide(seen, 0, "")
    assert reply["action"] == {"type": "press", "key": "tab"}
    assert dec["tier"] is Tier.MENU_OR_DIALOGUE and not s.driver.decision.asked


def test_modal_appearing_during_choice_cancels(flying):
    s, p = flying(life._Mind())
    s.cur.update(mode=2, top_menu=1009)

    def choose(*args, **kwargs):
        s.cur["load_confirm"] = True
        return pilot.Choice("pick_0", sure=1)

    s.driver.decision.choose = choose
    reply, dec = p.consult(
        dict(menu=dict(kind="dialogue", options=[dict(i=0, label="Accuse"), dict(i=1, label="Goodbye")])),
        1,
        "",
        nearby_refs=set(),
        n_options=2,
    )
    assert s.cur["load_confirm"] and reply["action"] == {"type": "press", "key": "tab"}


def test_only_latest_epoch_runs_after_inflight_quest_changes(flying):
    planner = life._Planner(dict(strategy="old"), dict(strategy="new"))
    s, p = flying(life._Mind(), planner)
    entered, release = threading.Event(), threading.Event()
    original = planner.plan

    def wait(*args):
        entered.set()
        assert release.wait(3)
        return original(*args)

    planner.plan = wait
    try:
        p._wake_planner({"where": "first"}, 1)
        assert entered.wait(2)
        old = p.planning
        for turn in (2, 3, 4):
            s.cur.update(active_quests=[dict(id="123", stage=turn)])
            p._wake_planner({"where": turn}, turn)
        assert p.planner.epoch == 3 and p.brain.refresh_pending
        assert not planner.asked
    finally:
        release.set()
    assert old.done.wait(2)
    until = time.monotonic() + 2
    while p.planning and time.monotonic() < until:
        p._take_plan(5)
        time.sleep(0.001)
    assert [x["where"] for x in planner.told] == ["first", 4]
    assert p.plan.strategy == "new" and not p.brain.refresh_pending


@pytest.mark.parametrize("change", ["world_frame", "save_loads", "discontinuity", "death", "handover"])
def test_completed_plan_cannot_cross_world_boundary(flying, change):
    s, p = flying(life._Mind(), life._Planner(dict(strategy="obsolete")))
    s.cur.update(world_frame=60, save_loads=1)
    p._wake_planner({}, 0)
    assert p.planning.done.wait(2)
    p._poll_planner()
    assert p._pending_reply
    if change == "handover":
        s.handed_over = True
    elif change == "death":
        s.cur["hp"] = 0
        s._situation_ctrl = p
        s._entered_world = True
        assert PlaySession._game_over(s) == "dead"
    else:
        s.cur[change] = {"world_frame": 1, "save_loads": 2, "discontinuity": "reload"}[change]
    p._take_plan(1)
    assert p.planner.epoch >= 1 and not p.plan and not p.brain.refresh_pending


def test_timeout_does_not_commit_late_reply_or_overlap(flying):
    planner = life._Planner(dict(strategy="too late"))
    s, p = flying(life._Mind(), planner)
    release, entered = threading.Event(), threading.Event()
    original = planner.plan

    def wait(*args):
        entered.set()
        assert release.wait(3)
        return original(*args)

    planner.plan = wait
    now = 0
    p.planner = AsyncPlanner(pilot._plan, timeout_s=1, clock=lambda: now)
    try:
        p._wake_planner({}, 0)
        old = p.planning
        assert entered.wait(2)
        now = 2
        p._take_plan(1)
        assert p._plan_failed and not p.brain.refresh_pending and not p.planning
        p._wake_planner({}, 2)
        assert not p.planning and not planner.asked
    finally:
        release.set()
    assert old.done.wait(2)
    p._take_plan(3)
    assert p.plan is None and s.rows[-1][1]["error"] == "timeout"


def test_failure_tracking_resets_on_local_progress(flying):
    s, p = flying(life._Mind())
    attempt(p)
    assert p.brain.failures[0].strikes == 1
    attempt(p)
    assert p.brain.failures[0].strikes == 2
    s.cur["pos"] = [1000, 0, 0]
    attempt(p, {"outcome": "arrived"})
    assert not p.brain.failures


def test_slotted_continuation_and_quest_memory():
    class Client:
        __slots__ = ("onward_state", "quest_memory")

    s = Client()
    s.onward_state = OnwardState()
    s.quest_memory = QuestMemory()
    onward.asked(s, dict(type="follow", ref="1234"), {})
    assert s.onward_state.led_by == {"1234"}
    assert quest_memory(s) is s.quest_memory


def test_partial_session_uses_native_state_without_recursing():
    s = PlaySession.__new__(PlaySession)
    s._onward = None
    onward.asked(s, {"type": "follow", "ref": "1234"}, {})
    s._lava_tries, s._charm_next = 2, "NPC"
    assert s.onward_state.lava_tries == 2 and s.onward_state.charm_next == "NPC"
    assert s.onward_state.led_by == {"1234"}


def test_visual_replan_waits_for_text_worker_and_supersedes_its_reply(flying, monkeypatch):
    s, p, pictures = setup_vision(flying, monkeypatch)
    started, release = threading.Event(), threading.Event()

    def slow_text(*args):
        started.set()
        assert release.wait(3)
        return life.Decision(reply={"strategy": "stale"})

    s.driver.planner.plan = slow_text
    try:
        pilot.RtPilot._wake_planner(p, {}, 0)
        assert started.wait(2)
        text = p.planning
        attempt(p)
        s.turn_index = 1
        attempt(p)
        assert p._diagnosing and not p.planning and not pictures
    finally:
        release.set()
    assert text.done.wait(2)
    p._take_vision()
    assert p._diagnosing.done.wait(2)
    p._take_vision()
    assert p._detour and not p.brain.refresh_pending and len(pictures) == 1
    p._take_plan(3)
    assert p.plan is None and [row["source"] for _, row in s.rows] == ["vision"]
