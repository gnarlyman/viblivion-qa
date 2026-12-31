"""One quest at a time: play/rt_play/focus.py and what the pilot does with it."""

import pytest

from tests import test_rt_play_life as life
from vibqa.rt_play import focus, pilot

flying = life.flying
FENCE, PILGRIM = "Unfriendly Competition", "Pilgrimage"
JOURNAL = {FENCE: "Watch the shop after it closes.", PILGRIM: "See the Prophet in Anvil."}


def _plan(quest, *steps, **more):
    steps = steps or ({"type": "fast_travel", "query": "Anvil"},)
    return {"strategy": "go on", "steps": [{"action": a, "why": "so"} for a in steps],
            **({"quest": quest} if quest else {}), **more}


@pytest.mark.parametrize("reply, quest", [
    ({"quest": "pilgrimage"}, PILGRIM),
    ({"quest": "Nothing she has", "errand": "Pilgrimage: the Prophet is outside."}, PILGRIM),
    ({"errand": "Unfriendly Competition first, Pilgrimage later"}, FENCE),
    ({"strategy": "Sell what is too heavy."}, None), (None, None),
])
def test_which_quest_a_plan_is_for(reply, quest):
    assert focus.serves(reply, JOURNAL) == quest


@pytest.fixture
def on_quest(flying, monkeypatch):
    def make(*plans):
        journal = dict(JOURNAL)
        monkeypatch.setattr(pilot.quest_log, "current", lambda s: journal)
        s, p = flying(life._Mind(), life._Planner(
            _plan(FENCE, {"type": "wait_hour", "until": 20}, {"type": "survey", "query": "Thoronir"}),
            *plans))
        ask(p, 0)
        assert p.focus.quest == FENCE and len(p.plan.open) == 2
        return s, p, journal

    return make


def ask(p, turn, wish=None):
    p._wish, p._plan_after = wish or p._wish, 0.0
    p._wake_planner({}, turn)
    assert p.planning and p.planning.done.wait(2)
    p._poll_planner()
    p._take_plan(turn)


@pytest.mark.parametrize("why", [pilot.NOT_FIT, pilot.LAST_STEP, pilot.NO_MOVE])
def test_a_doubt_does_not_change_the_quest(on_quest, why):
    """batch1_neutral_124 t9: in the shop of its quest, and then off to Anvil for another one."""
    s, p, _ = on_quest(_plan(PILGRIM), _plan(FENCE, {"type": "survey", "query": "Thoronir"}))
    ask(p, 5, why)
    assert p.focus.quest == FENCE and p.plan.steps[0].action["type"] == "wait_hour"
    ask(p, 6)
    assert s.driver.planner.told[1]["quest_under_way"] == FENCE
    assert s.driver.planner.asked[2] == focus.STAY + FENCE
    assert p.plan.steps[0].action["query"] == "Thoronir" and p._wish is None


def test_a_planner_that_insists_gets_its_way(on_quest, monkeypatch):
    """With open untried ways, 1-turn turned_down does not auto-pass; surrender requires 2 prior refusals."""
    _, p, _ = on_quest(_plan(PILGRIM), _plan(PILGRIM), _plan(PILGRIM))
    p.expedition = pilot.commitment.Expedition(
        quest=FENCE, entry=JOURNAL[FENCE], kind="city_interior", root_cell="00012345"
    )
    monkeypatch.setattr(
        p,
        "_open_ways",
        lambda cells, target=None: {
            "untried": ["Shop Cellar 000475F4"],
            "way_left": "12m",
            "way_back_later": "95m",
        },
    )
    ask(p, 5, pilot.NOT_FIT)
    assert p.focus.quest == FENCE and "not tried: Shop Cellar 000475F4" in (p._wish or "")
    ask(p, 6)
    assert p.focus.quest == FENCE and p.expedition is not None  # 2nd unverified try still refused!
    ask(p, 7)
    assert p.focus.quest == PILGRIM and p.expedition is None and p.plan.steps[0].action["query"] == "Anvil"


@pytest.mark.parametrize(
    "release, freed",
    [("journal", True), ("closed", True), ("failed", False), ("foes", False)],
)
def test_what_sets_her_free(on_quest, monkeypatch, release, freed):
    _, p, journal = on_quest(_plan(PILGRIM))
    p.expedition = pilot.commitment.Expedition(
        quest=FENCE, entry=JOURNAL[FENCE], kind="city_interior", root_cell="00012345"
    )
    if release == "journal":
        journal[FENCE] = "Thoronir met somebody."
    elif release == "closed":
        del journal[FENCE]
    elif release == "failed":
        p.plan.steps[0].state = "failed"
    else:
        monkeypatch.setattr(p, "_foes", lambda *a: [{"ref": "1"}])
    ask(p, 5, pilot.NOT_FIT)
    assert (p.focus.quest == PILGRIM) is freed


def test_omitted_quest_does_not_silently_bypass_focus(on_quest):
    _, p, journal = on_quest(_plan(None, {"type": "fast_travel", "query": "Chorrol"}))
    assert p.focus.strays(None, journal) is True
    ask(p, 5, pilot.LAST_STEP)
    assert p.focus.quest == FENCE and p.plan.steps[0].action["type"] == "wait_hour"


def test_a_quest_that_the_game_broke_lets_her_go_once_a_second_plan_says_so(on_quest):
    """batch1_neutral_161 t20: "Syl's scene has stalled", and three plans for another quest were refused."""
    issue = {"kind": "engine_bug", "summary": "The scene does not begin.", "ref": "000131C5"}
    s, p, _ = on_quest(*[_plan(PILGRIM, suspected_issue=issue)] * 2)
    s._stash = {"containers": {}, "hours": 5.0, "quest_calls": {FENCE: {"stage": 10, "times": 1, "at": 4.9,
                                                                     "here": True}}}
    ask(p, 5, pilot.LAST_STEP)
    assert p.focus.quest == FENCE and not pilot.quest_spots.silent(s, FENCE)  # one plan can be wrong
    ask(p, 5 + pilot.FRESH)
    assert pilot.quest_spots.silent(s, FENCE)
    assert p.focus.quest == PILGRIM and p.plan.steps[0].action["query"] == "Anvil"


def test_a_named_in_place_step_keeps_the_quest(on_quest):
    _, p, _ = on_quest(_plan(FENCE, {"type": "repair"}))
    ask(p, 5, pilot.LAST_STEP)
    assert p.focus.quest == FENCE and p.plan.steps[0].action["type"] == "repair"


@pytest.mark.parametrize("wish, left", [(pilot.NOT_FIT, None), (pilot.NO_MOVE, None),
                                        (pilot.OFFER, pilot.OFFER)])
def test_a_step_that_was_done_answers_the_doubt_before_it(on_quest, wish, left):
    """The doubt of t6 was about the way out of the Fringe. The steps of t6 to t8 did what the plan said."""
    _, p, _ = on_quest()
    step = p.plan.open[0]
    p._doing, p._ends, p._wish = ("wait_hour", "wait_hour", step), ["waited"], wish
    p._judge(3)
    assert step.state == "done" and p._wish == left


@pytest.mark.parametrize("why, after, stays", [
    ("Reach the correct chapel.", "Identify the preacher outside the chapel.", True),
    ("Look at the chapel from in front of it.", "Go on.", True), ("Pray at the altar.", "Go on.", None)])
def test_who_looks_for_somebody_before_a_house_does_not_go_in(why, after, stays):
    plan, _, _ = pilot.read_plan({"strategy": "s", "steps": [
        {"action": {"type": "travel", "query": "Chapel of Dibella"}, "why": why},
        {"action": {"type": "survey", "query": "Prophet"}, "why": after}]})
    assert plan.steps[0].action.get("outside") is stays and "outside" not in plan.steps[1].action


def _trip(p, step, *ends):
    for end in ends:
        p._doing, p._ends = ("travel Wayshrine of Zenithar", "travel", step), end.split()
        p._judge(3)


@pytest.mark.parametrize("ends, state, tries", [
    (["searched", "travelled searched hostile_near"], "open", 0),  # t99 to t102, as they were recorded
    (["searched", "hostile_near", "searched", "hostile_near", "searched"], "open", 1),  # t87 to t94
    (["searched", "searched"], "failed", 2),  # the Wayshrine of Talos: nothing to go to
    (["searched", "stuck"], "failed", 2), (["searched stuck", "searched hostile_near"], "open", 1)])
def test_the_search_before_a_trip_is_no_failed_try(on_quest, ends, state, tries):
    _, p, _ = on_quest(_plan(FENCE, {"type": "travel", "query": "Wayshrine of Zenithar"}))
    ask(p, 5, pilot.LAST_STEP)
    step = p.plan.open[0]
    _trip(p, step, *ends)
    assert (step.state, step.tries) == (state, tries)


def test_a_trip_that_an_enemy_stopped_comes_before_the_next_plan(on_quest):
    """batch1_neutral_125 t102: a bear on the way to Zenithar, and the new plan went on to Stendarr."""
    trip = {"type": "travel", "query": "Wayshrine of Zenithar"}
    _, p, _ = on_quest(_plan(FENCE, trip), _plan(FENCE, {"type": "travel", "query": "Wayshrine of Stendarr"}))
    ask(p, 5, pilot.LAST_STEP)
    step = p.plan.open[0]
    _trip(p, step, "searched")
    p._last = [step]
    _trip(p, step, "travelled searched hostile_near")
    ask(p, 10, pilot.LAST_STEP)
    assert [x.action["query"].split()[-1] for x in p.plan.open] == ["Zenithar", "Stendarr"]
