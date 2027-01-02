"""Integration checks at the running pilot boundary, with no game or provider."""

import threading
import time

import pytest

from tests import test_rt_play_life as life
from tests.test_rt_play_pilot_cutover import attempt, setup_vision
from vibqa.play import onward
from vibqa.play.brain import AsyncPlanner, OnwardState, Tier
from vibqa.play.quests.memory import QuestMemory, quest_memory
from vibqa.play.results import ActionResult
from vibqa.play.session import PlaySession
from vibqa.play.state import CharState
from vibqa.rt_play import moves, pilot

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


def test_the_door_she_swam_to_through_lava_is_opened(flying):
    s, p = flying(life._Mind(), life._Planner())
    s.cur.update(in_lava=True, target=dict(ref="0x00026C41", form_type=24))
    arrived = {"action": "go_to", "result": ActionResult.from_legacy("go_to", dict(outcome="arrived"))}
    assert p.decide({"last": arrived}, 0, "")[0]["action"] == {"type": "activate"}
    used = {"action": "activate", "result": {"outcome": "completed"}}  # and she is still in there
    assert p.decide({"last": used}, 1, "")[0]["action"] == {"type": "rejoin_path"}


def test_she_braces_as_long_as_she_falls_and_no_longer(flying):
    """batch1_knight_165 and _166: in the air for 25 seconds, on the same spot, and nothing but waiting."""
    _, p = flying(life._Mind(), life._Planner())
    falls = ((1.5, 900.0), (1.8, 700.0), (2.1, 700.0), (2.1, 700.0), (2.4, 650.0), (0.0, 650.0), (0.3, 650.0))
    hangs = [p._hangs(dict(pos=[0.0, 0.0, z], body=dict(fall_time=fell))) for fell, z in falls]
    assert hangs == [False, False, True, True, False, False, False]


def test_ai1268_hanging_with_sub_unit_tremor_counts_as_hanging(flying):
    """batch1_knight_237 (AI-1268): z trembles by 0.0-0.5 units while fall_time grows."""
    _, p = flying(life._Mind(), life._Planner())
    samples = (
        (1.38, -311.9),
        (1.52, -312.0),
        (1.65, -312.1),
        (2.03, -312.2),
        (2.87, -312.5),
        (3.30, -312.5),
    )
    hangs = [p._hangs(dict(pos=[0.0, 0.0, z], body=dict(fall_time=fell))) for fell, z in samples]
    assert hangs == [False, True, True, True, True, True]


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


def test_the_pause_menu_is_left_by_its_button(flying):
    """batch1_good_124 pressed Tab there from t5103 to t5113, until it counted as stalled."""
    s, p = flying(life._Mind("pick_0"))
    s.cur.update(mode=2, top_menu=1013)
    rows = [dict(i=i, label=label) for i, label in enumerate(("Load", "Return", "Options", "Quit"))]
    menu = dict(kind="pause", text=["Save", "Paused"], options=rows)
    reply, _ = p.decide(dict(menu=menu), 0, "")
    assert reply["action"] == {"type": "menu_select", "option": 1}
    assert [m.action for m in moves._menu(dict(menu=menu), "", False)] == [reply["action"]]


def _box(top, text, *labels):
    """A message box as the game reports it: batch1_neutral_120 t158, batch1_neutral_123 t18."""
    tiles = [dict(i=0, p=-1, n="background", id=1, tg=1, v=1)] if top == 1001 else []
    tiles.append(dict(i=1, p=-1, n="message_text" if top == 1001 else "map_item_body", tg=0, v=1, s=text))
    for n, label in enumerate(labels, 1):
        name = f"button_{n}" if top == 1001 else "qadd_button"
        tiles.append(dict(i=10 * n, p=-1, n=name, id=3 + n, tg=1, v=1))
        tiles.append(dict(i=10 * n + 1, p=10 * n, n=f"{name}_text", id=-1, tg=0, v=1, s=label))
    menu = dict(kind="message" if top == 1001 else "generic", text=[text],
                options=[dict(i=i, label=label) for i, label in enumerate(labels)])
    return dict(mode=2, top_menu=top, menu_class=top, menu_tiles=tiles), menu


@pytest.mark.parametrize("top, text, labels", [
    (1011, "I should place the Focus Crystal in its Judgment Nexus to continue.", ["Continue"]),
    (1011, "I've inherited an underground lair.", ["Continue", "Make this my active quest"]),
    (1001, "Door opened with Key to Mania.", ["Ok"]),
    (1001, "Make a pilgrimage to a Wayshrine of Julianos.", ["Done"]),
    (1001, "Travel to Bruma East Gate?", ["Yes", "No"]),
    (1001, "Before exiting the sewers, you may revise your character.",
     ["Edit Race", "Edit Birthsign", "Edit Class", "Finished - Exit Sewers"]),
])
def test_who_decides_answers_the_games_message_boxes(flying, top, text, labels):
    s, p = flying(life._Mind("pick_0"))
    obs, menu = _box(top, text, *labels)
    s.cur.update(obs)
    s.driver.name = "a model"
    reply, _ = p.decide(dict(menu=menu), 0, "")
    assert reply["action"] == {"type": "menu_select", "option": 0}


@pytest.mark.parametrize("page, kind", [(1002, "inventory"), (1023, "map"), (1022, "magic"), (1003, "stats")])
def test_her_own_pages_are_no_hijack(flying, page, kind):
    # batch1_good_110 t3925 dropped seven things she could not carry from the open pack.
    s, p = flying(life._Mind("pick_0"))
    s.cur.update(mode=2, top_menu=1, menu_class=page)
    menu = dict(kind=kind, options=[dict(i=0, label="Orcish Gauntlets")])
    assert p._preempt(dict(menu=menu), 0, "") is None
    s.cur["menu_class"] = 1038
    assert p._preempt(dict(menu=menu), 0, "")


def test_a_teacher_of_spells_is_a_known_counter_and_any_menu_is_left_by_its_own_button(flying):
    """vanilla_new_evil_008 pressed Tab five times before Volanaro's spells, where it does nothing."""
    s, p = flying(life._Mind("pick_0"))
    exits = [dict(i=0, label="Bound Sword"), dict(i=10, label="Exit")]
    s.cur.update(mode=2, top_menu=1037)
    assert p._preempt(dict(menu=dict(kind="spell_shop", options=exits)), 0, "") is None
    s.cur["top_menu"] = 1039
    reply, _ = p._preempt(dict(menu=dict(kind="menu_1039", options=exits)), 0, "")
    assert reply["action"] == {"type": "menu_select", "option": 10}
    s.cur["top_menu"] = 1044  # there it would end the game
    reply, _ = p._preempt(dict(menu=dict(kind="menu_1044", options=exits)), 0, "")
    assert reply["action"] == {"type": "press", "key": "tab"}


@pytest.mark.parametrize("text", [
    "Are you sure you want to load this game? All unsaved progress will be lost.",
    "Return to the main menu?  Unsaved data will be lost.",
])
@pytest.mark.parametrize("labels, no", [(["Yes", "No"], 1), (["No", "Yes"], 0)])
def test_a_box_that_leaves_the_game_is_turned_down(flying, text, labels, no):
    s, p = flying(life._Mind("pick_0"))
    obs, menu = _box(1001, text, *labels)
    s.cur.update(obs)
    reply, dec = p.decide(dict(menu=menu), 0, "")
    assert reply["action"] == {"type": "menu_select", "option": no}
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
