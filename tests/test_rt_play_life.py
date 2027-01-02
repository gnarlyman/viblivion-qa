"""`rt-play` for a character with goals: the list of moves, the two models, and the loop that never stops the
game (AI-526)."""

from __future__ import annotations

import json
import threading
import time
from collections import deque
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from vibqa.play import care, career, smalltalk
from vibqa.play import protocol as P
from vibqa.play.cli import add_play_parser
from vibqa.play.drivers import PLAYED_BY_MODEL, Decision
from vibqa.play.nav import near
from vibqa.play.session import PlayOptions, PlaySession, driver_rules
from vibqa.rt_play import lives, minds, pilot
from vibqa.rt_play import moves as M

BANDIT = {"ref": "0000AAAA", "type": "NPC_", "name": "Bandit", "dist": 213.0, "hostile": True,
          "health_pct": 80}
SMITH = {"ref": "0000BBBB", "type": "NPC_", "name": "Tertia Viducia", "dist": 426.0}
DOOR = {"ref": "0000CCCC", "type": "DOOR", "name": "Door", "leads_to": "Chapel", "dist": 100.0,
        "back_to_previous": True}


def _keys(rows):
    return [r.key for r in rows]


# --- the list of moves ---

def test_the_plan_comes_first_and_each_action_only_once():
    seen = {"nearby": [SMITH, DOOR]}
    ask = {"type": "ask", "ref": SMITH["ref"]}
    rows = M.listed(seen, plan=[("plan_1", "ask her", ask)], quests=["A Venerable Vintage"], unasked=set())
    assert _keys(rows) == ["plan_1", "quest_1", "door_Door_0000CCCC"]
    assert "to Chapel" in rows[2].text and "came from" in rows[2].text


def test_what_is_not_allowed_now_is_not_on_the_list():
    rows = M.listed({"nearby": [BANDIT, SMITH]}, allowed=lambda a: None if a["type"] == "ask" else a)
    assert _keys(rows) == ["fight_Bandit_0000AAAA", "leave_Bandit_0000AAAA"]


def test_the_way_to_a_door_is_there_once_and_a_dead_end_is_called_one():
    """AI-785. The weighed move runs past enemies, the door's own does not: the same door all the same."""
    weighed = {"id": "withdraw_via_P1", "summary": "Approach P1", "action": {
        "type": "go_to", "ref": DOOR["ref"], "past_enemies": True}}
    cabin = {**DOOR, "ref": "0000DDDD", "back_to_previous": False, "dead_end": True}
    rows = M.listed({"nearby": [DOOR, cabin], "situation": {"hostiles": [], "options": [weighed]}})
    assert _keys(rows) == ["withdraw_via_P1", "door_Door_0000DDDD"]
    assert rows[1].text.endswith(", a dead end")


def test_getting_away_from_several_is_one_move_and_a_weighed_one_goes_before_it():
    """Four of them came at Mazgra, and four moves said to get away from one of them (AI-709)."""
    foes = [{"ref": f"0000AAA{n}", "type": "CREA", "name": "Imp", "hostile": True, "dist": 100 * n}
            for n in range(1, 5)]
    rows = M.listed({"nearby": foes})
    assert [r.action["ref"] for r in rows if r.action["type"] == "retreat"] == ["0000AAA1"]
    assert sum(r.action["type"] == "attack" for r in rows) == 4
    weighed = {"id": "pull_and_isolate", "summary": "Pull one away", "action": {"type": "retreat",
                                                                               "ref": "0000AAA3"}}
    rows = M.listed({"nearby": foes, "situation": {"hostiles": foes, "options": [weighed]}})
    assert [r.key for r in rows if r.action["type"] == "retreat"] == ["pull_and_isolate"]


@pytest.mark.parametrize("heard, offered", [([False, True], True), ([True, True], False)])
def test_asking_about_everything_is_offered_only_while_something_is_new(heard, offered):
    options = [{"i": i, "label": f"topic {i}", **({"already_heard": True} if h else {})}
               for i, h in enumerate(heard)]
    options.append({"i": 2, "label": "Goodbye", "already_heard": True})
    rows = M.listed({"menu": {"kind": "dialogue", "options": options}})
    assert ("ask_all" in _keys(rows)) is offered and "pick_0" in _keys(rows) and rows[-1].key == "pick_2"


def test_a_question_takes_an_answer_and_nothing_else():
    """batch1_good_003 went on asking and pressing Tab while Chanel waited for an answer (AI-770)."""
    options = [{"i": 0, "label": "Yes, I accuse you."}, {"i": 1, "label": "No, I'm not accusing you."}]
    plan = [("plan_1", "ask her", {"type": "ask", "ref": "0002BA87"})]
    rows = M.listed({"menu": {"kind": "dialogue", "options": options}}, plan=plan)
    assert _keys(rows) == ["pick_0", "pick_1"]
    assert "close" in _keys(M.listed({"menu": {"kind": "dialogue", "options": []}}, plan=plan))


def test_over_the_carry_limit_the_first_move_is_to_drop_the_least_in_one_action():
    """75 decisions went into turning pages of the pack, and the best things were let go (AI-529)."""
    heavy = {"over_encumbered": {"over_by": 90}, "nearby": [SMITH]}
    world = next(r for r in M.listed(heavy) if r.key == "lighten")
    menu = {"kind": "inventory", "options": [{"i": 0, "label": "Club", "stats": {"weight": 8}}]}
    pack = M.listed({**heavy, "menu": menu})
    assert world.action == pack[0].action == {"type": "drop"} and _keys(pack)[1:3] == ["pick_0", "drop_0"]
    assert "drop_0" not in _keys(M.listed({"menu": menu}))
    reply = {"action": {"type": "drop"}, "why": "", "note": ""}
    assert P.validate_reply(reply, senses=3, clean=True)["action"] == {"type": "drop"}
    with pytest.raises(P.ActionError):
        P.validate_reply(reply, senses=3, clean=True, menu_kind="dialogue")


def test_the_pack_is_not_opened_for_a_ring_that_is_not_worn():
    """It only opened the pack. rt_life_48 went on from there to its mortar, and mixed by hand (AI-726)."""
    seen = {"readiness": {"bonus_gear": [{"name": "Phylactery of Litheness", "on": False}]}}
    assert "open_pack" not in _keys(M.listed(seen))
    assert "open_pack" in _keys(M.listed({"broken_gear": ["Fur Shield"]}))


def test_too_heavy_in_a_fight_she_can_strike_or_drop_things_but_not_run():
    """AI-673: a spell of Burden, eight enemies, and no way offered to be rid of the weight."""
    foes = {"hostiles": [{"ref": "FF000001"}], "options": [
        {"id": "engage_guarded", "action": {"type": "attack", "ref": "FF000001", "style": "guarded"}},
        {"id": "funnel_to_P2", "action": {"type": "evade", "option": 0}}]}
    heavy = {"over_by": 38.3, "burden_ends_s": 22}
    rows = M.listed({"situation": foes, "over_encumbered": heavy})
    assert _keys(rows) == ["lighten", "engage_guarded"] and "in 22 s" in rows[0].text
    assert _keys(M.listed({"situation": foes})) == ["engage_guarded", "funnel_to_P2"]


def test_pinned_by_her_pack_she_is_offered_nothing_that_needs_a_step():
    """In the well she tried the ladder, Falcar, the body and a spar with 81 too much on her back (AI-536)."""
    goals = {"open": [{"goal": "Strength +5", "how": "Use spar."}, {"goal": "Brew", "how": "Use brew."}]}
    seen = {"over_encumbered": {"over_by": 81}, "nearby": [SMITH, DOOR], "your_goals": goals}
    plan = [("plan_1", "to Falcar", {"type": "travel", "query": "Falcar"})]
    assert _keys(M.listed(seen, plan=plan, quests=["Hunt"])) == ["lighten", "open_pack", "brew_now"]
    assert "plan_1" in _keys(M.listed({**seen, "over_encumbered": None}, plan=plan))


def test_what_is_heavy_and_useless_can_be_dropped_before_she_is_pinned():
    rows = M.listed({"ballast": {"items": ["Ring of Burden"]}, "nearby": [SMITH]})
    row = next(r for r in rows if r.key == "lighten")
    assert row.action == {"type": "drop"} and "Ring of Burden" in row.text and len(rows) > 1


def test_a_menu_is_left_by_its_own_button_and_by_tab_when_it_has_none():
    """Tab does nothing at the list of a smith. Veyra pressed it five times, and that ended the session."""
    def leave(kind, *labels):
        rows = M.listed({"menu": {"kind": kind, "options": [
            {"i": i, "label": label} for i, label in enumerate(labels)]}})
        assert not {f"Choose \"{label}\"" for label in ("Exit", "Close")} & {row.text for row in rows}
        return [row.action for row in rows if row.key == "close"]

    assert leave("item_selection", "Repair all", "Exit") == [{"type": "menu_select", "option": 1}]
    assert leave("lockpick", "Close", "Auto Attempt") == [{"type": "menu_select", "option": 0}]
    assert leave("inventory", "All tab") == [{"type": "press", "key": "tab"}]


def test_a_way_out_that_did_nothing_is_not_tried_twice(flying):
    """vanilla_new_knight_006 pressed Tab six times before a smith's list, and that ended the session."""
    smith = {"kind": "item_selection", "options": [{"i": 0, "label": "Exit"}]}
    tab, button = {"type": "press", "key": "tab"}, {"type": "menu_select", "option": 0}

    def leave(menu, in_vain=None):
        return next(row.action for row in M.listed({"menu": menu}, in_vain=in_vain) if row.key == "close")

    assert leave(smith) == button and leave(smith, button) == tab and leave(smith, tab) == button
    assert M.face({"menu": smith}) == M.face({"menu": dict(smith)}) != M.face({"menu": {"kind": "book"}})
    assert M.face({}) is None


def test_ai1214_persuasion_menu_leaves_via_done_button():
    """vanilla_new_knight_054 pressed Tab five times in persuasion; Done is its way out."""
    wheel = {
        "kind": "persuasion",
        "options": [
            {"i": 0, "label": "Start"},
            {"i": 1, "label": "Bribe"},
            {"i": 2, "label": "Done"},
        ],
    }
    rows = M.listed({"menu": wheel})
    assert _keys(rows) == ["pick_0", "pick_1", "close"]
    assert next(r.action for r in rows if r.key == "close") == {"type": "menu_select", "option": 2}

    other = {
        "kind": "enchantment",
        "options": [{"i": 0, "label": "Create"}, {"i": 1, "label": "Done"}],
    }
    other_rows = M.listed({"menu": other})
    assert _keys(other_rows) == ["pick_0", "pick_1", "close"]
    assert next(r.action for r in other_rows if r.key == "close") == {"type": "press", "key": "tab"}


def test_a_shop_is_left_to_sell_and_buy_but_for_what_the_plan_names():
    goods = [
        {"i": 0, "label": "Witsplinter", "stats": {"value": 331}},
        {"i": 1, "label": "Yarn", "stats": {}},
        {"i": 2, "label": "Weapons tab"},
    ]
    shop = {"kind": "container", "barter": True, "options": goods, "sell": {"action": {"type": "sell"}}}
    named = _keys(M.listed({"menu": shop}, wanted="Buy yarn here"))
    assert named == ["sell_all", "pick_1", "pick_2", "close"]
    assert _keys(M.listed({"menu": shop}, lost=True)) == ["sell_all", "close"]


def test_chores_come_from_the_goals_and_not_in_a_fight():
    seen = {"your_goals": {"open": [{"goal": "Worn gear in good repair", "how": "Use repair."}]}}
    assert "repair_now" in _keys(M.listed(seen))
    assert "repair_now" not in _keys(M.listed({**seen, "situation": {"hostiles": [BANDIT]}}))


def test_a_healing_card_that_opens_the_pack_becomes_heal():
    card = {"id": "open_inventory_to_drink", "summary": "Drink",
            "action": {"type": "press", "key": "inventory"}}
    rows = M.listed({"situation": {"options": [card]}, "injury": {"missing_hp": 90}})
    assert [r.action for r in rows] == [{"type": "heal"}]


# --- the models ---

def _mind(answer, status=200, provider="gemini-decision"):
    sent = []

    def reply(request):
        sent.append((request, json.loads(request.content)))
        return httpx.Response(status, json=answer)

    http = httpx.Client(transport=httpx.MockTransport(reply))
    return minds.DecisionMind(provider, "m", key="k", http=http), sent


def test_decision_2_picks_the_likeliest_move_and_answers_the_questions():
    mind, sent = _mind({"answers": {"next": {"choice": "a", "probabilities": {"a": 0.2, "b": 0.8}},
                                    "new_plan": {"noul": 0.9}}, "usage": {"total_input_tokens": 2000}})
    out = mind.choose("state", {"a": "go", "b": "stay"}, {"new_plan": "still good?"}, b"\xff\xd8jpeg")
    assert (out.key, out.sure, out.cost_usd, out.error) == ("b", 0.8, 0.0002, None)
    assert out.says == {"new_plan": 0.9}
    request, body = sent[0]
    assert str(request.url) == minds.APIS["gemini-decision"][0] and request.headers["x-goog-api-key"] == "k"
    assert body["questions"]["next"]["criteria"] == {"a": "go", "b": "stay"}
    assert [b["type"] for b in body["input"]] == ["text", "image"]


@pytest.mark.parametrize("status, answer, calls", [
    (400, {"error": "bad"}, 1), (503, {}, minds.TRIES),
    (200, {"answers": {"next": {"choice": "z"}}}, minds.TRIES)])
def test_an_error_is_told_and_never_raised(monkeypatch, status, answer, calls):
    monkeypatch.setattr(minds.time, "sleep", lambda s: None)
    mind, sent = _mind(answer, status)
    out = mind.choose("state", {"a": "go", "b": "stay"})
    assert out.key is None and out.error and len(sent) == calls


def test_a_model_that_writes_can_choose_too():
    said = 'Sure: {"next": "b", "new_plan": 0.1}'
    mind = minds.DecisionMind("claude-cli", "m", write=lambda *a, **k: (said, {}))
    out = mind.choose("state", {"a": "go", "b": "stay"}, {"new_plan": "?"})
    assert out.key == "b" and out.says == {"new_plan": 0.1}


def test_a_plan_keeps_only_steps_she_can_take():
    plan, wants, errand = pilot.read_plan({
        "strategy": "Sell, then the well.", "goal": "quests", "errand": "ring",
        "steps": [{"action": {"type": "travel", "query": "Borba", "ref": ""}, "why": "sell"},
                  {"action": {"type": "menu_select", "option": 3}, "why": "no"}],
        "look_up": [{"topic": "journal", "query": "x"}, {"topic": "gossip"}]})
    assert [s.action for s in plan.steps] == [{"type": "travel", "query": "Borba"}]
    assert wants == [{"topic": "journal", "query": "x"}] and errand == "ring"
    assert pilot.read_plan("no json") is None and pilot.read_plan({"steps": []}) is None


# --- the loop ---

class _Session:
    """As much of a `PlaySession` as the pilot touches. `frames` is how long the game has run."""

    def __init__(self, tmp_path, mind, planner=None):
        self.dir, self.driver = tmp_path, SimpleNamespace(decision=mind, planner=planner)
        self.opt = PlayOptions(decision_mode="rt-play", real_time=True, senses=3)
        self.goal, self.build, self.rules = {"goal_text": "live"}, {"id": 1}, ""
        self.new_game, self.seq, self.turn_index = True, 0, 0
        self.cur = {"mode": 1, "hp": 100.0, "possessions": {"max_hp": 100.0}, "pos": [0, 0, 0], "nearby": []}
        self.held, self.rows, self.costs = [], [], []
        self.on_think = lambda: None
        self.overheard = smalltalk.Overheard()

    def flows(self):
        return True

    def execute(self, action, *, actor, phase, turnfile=None, hold=None):
        self.held.append((phase, hold, list(turnfile.lines)))
        self.on_think()

    def _honour_control(self):
        pass

    _check_wall = _check_shim_end = _honour_control

    def _t_ms(self):
        return 0

    def _latest_frame(self):
        return None

    def _recent(self):
        return []

    def _account(self, d):
        self.costs.append(d.cost_usd)

    def _append(self, name, row):
        self.rows.append((name, row))

    def _menu_kind_for(self, reply, seen):
        kind = (seen.get("menu") or {}).get("kind")
        action = reply.get("action") if isinstance(reply, dict) else None
        if (
            kind is None
            and self.new_game
            and isinstance(action, dict)
            and action.get("type") == "fast_travel"
        ):
            return "map"
        return kind


class _Mind:
    provider, model = "gemini-decision", "gemini-decision-2"

    def __init__(self, *picks, wait=None):
        self.picks, self.wait, self.asked = deque(picks), wait, []

    def choose(self, text, rows, asks, image=None, about=None):
        if image:
            return minds.Choice("sound", 1.0, {}, dict.fromkeys(asks, 0.01), 900, 0.0001, 0.7)
        if self.wait:
            self.wait.wait(5)
        self.asked.append((text, rows, asks))
        key = self.picks.popleft() if self.picks else next(iter(rows))
        return key if isinstance(key, minds.Choice) else minds.Choice(key, 0.9, {key: 0.9}, {}, 100, 0.00001)


class _Planner:
    provider, model = "claude-cli", "sonnet"

    def __init__(self, *plans):
        self.plans, self.asked, self.told = deque(plans), [], []

    def plan(self, goal, recent, strategy, seen, turn):
        self.asked.append(seen["why_you_are_asked"])
        self.told.append(seen)
        return Decision(reply=self.plans.popleft(), cost_usd=0.01)


@pytest.fixture
def flying(tmp_path, monkeypatch):
    monkeypatch.setattr(pilot.quest_spots, "waiting", lambda s: [("The Wayward Knight", None)])
    monkeypatch.setattr(pilot.quest_spots, "rows",
                        lambda s, title="", among=None: [] if among else [{"name": title, "ref": "00000001"}])
    monkeypatch.setattr(pilot.talk, "people", lambda s: [])
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: {})
    monkeypatch.setattr(pilot.errands, "take", lambda s, e: None)
    monkeypatch.setattr(pilot.preparation, "active", lambda goal: False)

    def make(mind, planner=None):
        s = _Session(tmp_path, mind, planner)
        return s, pilot.RtPilot(s)

    return make


def _until(done, seconds=5.0):
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        time.sleep(0.005)
    assert done()


def test_the_game_runs_on_while_the_model_chooses(flying):
    gate = threading.Event()
    s, p = flying(_Mind("quest_1", wait=gate))
    s.on_think = lambda: len(s.held) >= 3 and gate.set()
    reply, dec = p.consult({"nearby": [DOOR]}, 1, "", nearby_refs={DOOR["ref"]})
    assert reply["action"] == {"type": "travel", "query": "The Wayward Knight"}
    assert dec["source"] == "decision"
    assert len(s.held) >= 3 and all(phase == "think" for phase, _, _ in s.held)
    assert [n for n, _ in s.rows] == ["driver_io.jsonl"]


def test_an_answer_the_world_has_overtaken_is_asked_for_again(flying):
    gate = threading.Event()
    s, p = flying(_Mind(wait=gate))

    def hit():
        s.cur = {**s.cur, "hp": 60.0}

    s.on_think = hit
    with pytest.raises(P.Overtaken, match="hit"):
        p.consult({"nearby": [DOOR]}, 1, "", nearby_refs={DOOR["ref"]})
    gate.set()


def test_her_shield_is_up_while_she_thinks_with_an_enemy_close(flying):
    s, p = flying(_Mind())
    foe = {"ref": "0x0000AAAA", "ft": 35, "pos": [0, 200, 0], "dist": 200.0, "hostile": 1, "dead": 0}
    s.cur = {**s.cur, "nearby": [foe], "body": {"weapon_out": 1}}
    assert p._stance().lines == ["0 mouse_button 1 down"]
    s.cur["body"] = {"weapon_out": 0}
    assert p._stance().lines == []


def test_the_plan_is_made_beside_the_game_and_its_steps_join_the_list(flying):
    door = {"type": "go_to", "ref": DOOR["ref"]}
    planner = _Planner({"strategy": "Go in.", "steps": [{"action": door, "why": "the chapel"}]},
                       {"strategy": "Rest.", "steps": []})
    mind = _Mind("plan_1")
    s, p = flying(mind, planner)
    seen = {"nearby": [DOOR], "last": {"result": {"outcome": "arrived"}}}
    with pytest.raises(P.Overtaken):  # nothing better to do than to wait for the plan
        p.consult(seen, 1, "", nearby_refs={DOOR["ref"]})
    assert planner.asked == ["there is no plan yet"] and not mind.asked  # there was nothing to choose
    assert p.planning.done.is_set()
    p._take_plan(2)
    seen["nearby"] = [DOOR, {"ref": "0000EEEE", "type": "CREA", "name": "Rat", "dead": True, "dist": 90.0}]
    reply, dec = p.consult(seen, 2, "", nearby_refs={DOOR["ref"], "0000EEEE"})  # the body is worth a question
    assert reply["action"] == door and reply["note"] == "the chapel" and dec["from"] == "plan"
    assert "NEXT STEP" in mind.asked[0][1]["plan_1"] and "THE PLAN: Go in." in mind.asked[0][0]
    p._hear(seen)
    p._judge()  # arrived: the step is done, and with it the plan
    assert not p.plan.open and p._why_plan(seen, 3) == "every step is done or failed"


def test_the_next_step_of_a_new_plan_needs_no_question(flying, monkeypatch):
    """61 of 237 questions in rt_shara_06 only confirmed it. Barrels and guards had led to them (AI-549)."""
    monkeypatch.setattr(pilot.talk, "people", lambda s: [SMITH, {"ref": "0000AAA1"}])
    guard = {"ref": "0000AAA1", "type": "NPC_", "name": "Anvil Guard", "dist": 200.0}
    smith = {**SMITH, "dist": 300.0}
    barrel = {"ref": "0000AAA2", "type": "CONT", "name": "Barrel", "dist": 90.0}
    refs = {r["ref"] for r in (guard, smith, barrel, DOOR)}

    def chooses(nearby, step=None, seen=None, foes=(), times=1):
        mind = _Mind(*["plan_1"] * 5)
        s, p = flying(mind, _Planner())
        p._foes = lambda: bool(foes)
        p.plan = pilot.Plan("Go.", [step or _travel("Chapel"), _travel("Inn")], journal=p._journal())
        for turn in range(times):
            reply, dec = p.consult({"nearby": nearby, **(seen or {})}, turn, "", nearby_refs=refs)
            assert reply["action"]["query"] == "Chapel"
        return len(mind.asked), dec["source"]

    assert chooses([DOOR, barrel, guard]) == (0, "obvious")
    assert chooses([DOOR, smith])[0] == 1  # somebody she has not met: maybe there is a quest in it
    assert chooses([DOOR, smith], times=3)[0] == 1  # the same people again are nothing new
    assert chooses([DOOR], _travel("Chapel", tries=1))[0] == 1  # it has failed once
    assert chooses([DOOR], _travel("Chapel", cut=1))[0] == 0  # a fight broke it off, and that is over
    assert chooses([DOOR], foes=[1])[0] == 1
    assert chooses([DOOR], seen={"hp": 40.0, "max_hp": 100.0})[0] == 1


def test_a_request_holds_what_the_choice_needs(flying):
    """Her sheet and her goals were half of every request, also for a click on "Ok" (AI-549)."""
    goals = {"open": [{"goal": "Strength +5", "how": "Train Blunt."}]}
    seen = {"your_goals": goals, "readiness": {"missing": [{"need": "hammers"}]}, "nearby": []}
    plan = pilot.Plan("Go in.", [_travel("Chapel")])
    sheet = "An Orc knight. " * 90
    slim = pilot.brief(seen, sheet, plan, [], "An Orc knight who never steals.", planned=True)
    assert "WHO SHE IS: An Orc knight who never steals." in slim and "Strength" not in slim
    assert len(slim) < 400
    assert "Strength" in pilot.brief(seen, sheet, None, [], planned=True)  # no plan tells what to do
    assert sheet in pilot.brief(seen, sheet, plan, [])  # nobody has read it for her
    menu = {**seen, "menu": {"kind": "message", "text": "It is locked."}}
    assert "Strength" not in pilot.brief(menu, sheet, None, [], planned=True)


@pytest.mark.parametrize("color, spot, strange", [
    ((40, 60, 50), None, False), ((40, 60, 50), (255, 0, 255), True), ((40, 60, 50), (255, 220, 0), True),
    ((0, 0, 0), None, True)])
def test_a_fault_in_the_picture_is_seen_without_the_model(color, spot, strange):
    import io

    from PIL import Image
    im = Image.new("RGB", (640, 480), color)
    if color != (0, 0, 0):
        im.paste((150, 140, 120), (0, 0, 640, 200))
    if spot:
        im.paste(spot, (300, 200, 400, 300))
    out = io.BytesIO()
    im.save(out, "JPEG")
    assert pilot.odd(out.getvalue()) is strange


def test_every_call_is_written_down_with_what_it_was_for(tmp_path):
    from vibqa.rt_play import ledger
    path = tmp_path / ledger.NAME
    answer = {"answers": {minds.KEY: {"probabilities": {"a": 0.9, "b": 0.1}}}, "usage": {
        "total_input_tokens": 1200}}

    class Http:
        def post(self, *_, **__):
            return SimpleNamespace(raise_for_status=lambda: None, json=lambda: answer)

    mind = minds.DecisionMind("gemini-decision", "gemini-decision-2", key="k", http=Http(), ledger_at=path)
    mind.choose("x", {"a": "", "b": ""})
    mind.session = "s1"
    mind.choose("x", {"a": "", "b": ""})
    mind.choose("x", {"a": "", "b": ""}, about=lambda: ledger.DROPPED)
    mind.choose("x", {"a": ""})  # one move is no question
    answer["answers"] = {}  # an answer that names nothing is paid for as well, each time it is tried
    assert mind.choose("x", {"a": "", "b": ""}).error
    rows = ledger.read(path)
    assert [r["for"] for r in rows] == ["test", "choice", "dropped"] + ["choice"] * minds.TRIES
    reader = ledger.Reader(path)
    told = reader.summary()
    n = len(rows)
    assert told["all"] == {"calls": n, "tokens": 1200 * n, "usd": round(0.00012 * n, 6)}
    assert told["for"]["test"]["calls"] == 1 and reader.of("s1")["calls"] == len(rows) - 1
    assert reader.of("s1")["busiest_minute"] == len(rows) - 1 and reader.of("nobody") is None
    with path.open("a", encoding="utf-8") as f:
        f.write('{"at": "2026-12-2')  # still being written
    assert reader.summary()["all"]["calls"] == len(rows)


def test_sessions_from_before_the_count_are_added_once(tmp_path):
    from vibqa.rt_play import ledger
    d = tmp_path / "rt_old"
    (d / "situation").mkdir(parents=True)
    at = "2026-12-25T18:00:00+00:00"
    rows = [{"at": at, "tokens": 2000, "cost_usd": 0.0002}] * 3
    (d / "situation" / "choices.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    (d / "situation" / "looks.jsonl").write_text("{}\n{}\n", encoding="utf-8")
    (d / "driver_io.jsonl").write_text(json.dumps({"source": "planner", "usage": {"input_tokens": 50}}),
                                       encoding="utf-8")
    (d / "status.jsonl").write_text(json.dumps({
        "updated_at": at, "model": "gemini-decision-2 + claude-sonnet-5-6", "tokens": {"input": 8050}}
        ) + "\n", encoding="utf-8")
    assert ledger.backfill(tmp_path) == 4 and ledger.backfill(tmp_path) == 0
    told = ledger.summary(ledger.read(tmp_path / ledger.NAME))["for"]
    assert told["choice"] == {"calls": 3, "tokens": 6000, "usd": 0.0006}
    assert told["picture"] == {"calls": 2, "tokens": 2000, "usd": 0.0002}


def test_a_move_that_keeps_failing_leaves_the_list_and_a_step_is_given_up(flying):
    door = {"type": "go_to", "ref": DOOR["ref"]}
    s, p = flying(_Mind(*["plan_1"] * 5))
    p.plan = pilot.Plan("Go in.", [pilot.Step(door, "")], journal=p._journal())
    stuck = {"nearby": [DOOR, SMITH], "last": {"result": {"outcome": "stuck"}}}
    for turn in range(pilot.TRIES):
        p.consult(stuck, turn, "", nearby_refs={DOOR["ref"], SMITH["ref"]})
        p._hear(stuck)
        p._judge()
    assert p.plan.steps[0].state == "failed" and "a step failed" in p._wish
    rows = p._moves(stuck, lambda a: a)
    assert "door_Door_0000CCCC" not in _keys(rows) and "step_back" in _keys(rows)


def test_an_enemy_across_the_lava_is_left_alone_after_two_tries(flying):
    """Elara swam towards a Daedroth on the other shore and climbed back out, until she burned (AI-806)."""
    blow = {"type": "attack", "ref": "FF002C47", "style": "tactical"}
    s, p = flying(_Mind(*["plan_1"] * 5))
    p.plan = pilot.Plan("Kill it.", [pilot.Step(blow, "")], journal=p._journal())
    burnt = {"nearby": [DOOR], "last": {"action": "attack", "result": {"outcome": "in_lava"}}}
    for _ in range(pilot.TRIES):
        p._doing = M.same(blow), "attack", p.plan.steps[0]
        p._hear(burnt)
        p._judge()
    assert p.plan.steps[0].state == "failed" and p._used_up(M.same(blow))[0]
    walk = {"type": "go_to", "ref": DOOR["ref"]}
    for _ in range(pilot.TRIES):  # a walk that the lava broke off can go on
        p._doing = M.same(walk), "go_to", None
        p._hear({**burnt, "last": {**burnt["last"], "action": "go_to"}})
        p._judge()
    assert not p._used_up(M.same(walk))[0]


def test_a_place_she_twice_got_stuck_on_the_way_to_is_left_until_something_changes(flying, monkeypatch):
    """Each new plan named the pads behind the shut gates again, and rt_life_04 ran into them for minutes. The
    list of her last moves was long past the first tries by then (AI-584)."""
    pad = {"type": "go_to", "ref": DOOR["ref"]}
    s, p = flying(_Mind())
    s.cur |= {"cell_id": "0x00010341", "pos": [0.0, 0.0, 0.0]}
    for end in ("stuck", "timeout"):
        p._doing, p._ends = (M.same(pad), "go_to", None), [end]
        p._judge()
    p.lately.clear()
    seen = {"nearby": [SMITH]}

    def offered():
        p.plan = pilot.Plan("On.", [step := pilot.Step(pad, ""), _travel("Falcar")], journal=p._journal())
        return any(r.action == pad for r in p._moves(seen, lambda a: a)) and step.state == "open"

    assert not offered() and "got stuck on the way there twice" in p.since_plan[-1]
    s.cur["pos"] = [pilot.FROM_HERE + 1, 0.0, 0.0]  # from somewhere else there may be a way
    assert offered()
    s.cur["pos"] = [0.0, 0.0, 0.0]
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: {"Hunt": "It is open."})
    assert offered()


def test_what_there_is_nothing_of_to_do_is_settled_after_one_look(flying):
    """She checked her sound armor for twenty seconds, twice in five minutes (AI-535)."""
    repair = {"type": "repair"}
    s, p = flying(_Mind("plan_1"))
    p.plan = pilot.Plan("Mend.", [pilot.Step(repair, ""), _travel("Falcar")], journal=p._journal())
    how = {"open": [{"goal": "Worn gear in good repair", "how": "Use repair."}]}
    seen = {"nearby": [SMITH], "your_goals": how, "last": {"result": {"outcome": "no_eligible_gear"}}}
    p.consult(seen, 1, "", nearby_refs={SMITH["ref"]})
    p._hear(seen)
    p._judge()
    assert p.plan.steps[0].state == "done" and not p._wish
    assert not [r for r in p._moves(seen, lambda a: a) if r.action == repair]


@pytest.mark.parametrize(("action", "end"), [
    ({"type": "practice"}, "gained"), ({"type": "heal"}, "restored"),
    ({"type": "ask", "ref": SMITH["ref"]}, "closed"), ({"type": "practice"}, "too_slow"),
    ({"type": "ask", "ref": SMITH["ref"], "topic": "Bed"}, "choice")])
def test_what_went_well_is_no_failed_step(flying, action, end):
    # "a step failed: practice (gained)": a new plan for three cents, and seconds of standing around (AI-580).
    s, p = flying(_Mind("plan_1"))
    p.plan = pilot.Plan("Train.", [pilot.Step(action, ""), _travel("Falcar")], journal=p._journal())
    p._doing, p._ends = ("it", action["type"], p.plan.steps[0]), [end]
    p._judge()
    assert p.plan.steps[0].state == "done" and not p._wish


def test_when_dropping_was_not_enough_the_planner_hears_of_it(flying):
    s, p = flying(_Mind("lighten"))
    seen = {"over_encumbered": {"over_by": 81}, "last": {"result": {"outcome": "not_enough"}}}
    p.consult(seen, 1, "")
    p._hear(seen)
    p._judge()
    assert "too much to walk" in p._wish


def _travel(query, **more):
    return pilot.Step({"type": "travel", "query": query}, "", **more)


def test_a_walk_that_got_stuck_after_he_was_found_is_a_failed_step(flying):
    """`travel` looks the place up first, and `onward` walks there. Only the look-up was judged (AI-533)."""
    s, p = flying(_Mind("plan_1"))
    p.plan = pilot.Plan("Get the ring.", [_travel("Vidkun"), pilot.Step({"type": "loot"}, "")],
                        journal=p._journal())
    p.consult({}, 1, "", nearby_refs=set())
    for end in ("searched", "stuck"):
        p._hear({"last": {"result": {"outcome": end}}})
    p._judge()
    assert p.plan.steps[0].state == "open" and p.plan.steps[0].tries == 1 and "stuck" in p._wish


@pytest.mark.parametrize("step,now,state", [
    ({"type": "travel", "query": "Door to The Heartlands"}, "00006622", "done"),
    ({"type": "go_to", "ref": "00078C6C"}, "00006622", "done"),
    ({"type": "travel", "query": "Door to The Heartlands"}, "00019A52", "open"),  # still inside
    ({"type": "travel", "query": "Jensine"}, "00006622", "open"),
])
def test_a_door_she_has_come_through_meanwhile_is_no_step_any_more(flying, step, now, state):
    """batch1_neutral_117 left The Fringe for herbs while the plan to leave it was written. She went back in,
    and out again (AI-906)."""
    s, p = flying(_Mind())
    s.world = SimpleNamespace(doors_between=lambda a, b: ["00078C6C"] if (a, b) == ("00019A52", "00006622")
                              else [])
    s.name_of = lambda ref, base: "Door to The Heartlands"
    p._asked_in, s.cur = "00019A52", {**s.cur, "cell_id": now}
    plan = pilot.Plan("Leave.", [pilot.Step(step, ""), _travel("Thoronir")], journal=p._journal())
    behind = p._catch_up(plan)
    assert [x.state for x in plan.steps] == [state, "open"] and bool(behind) is (state == "done")


def test_a_step_waits_at_its_place(flying):
    """She looted "the body in the well" in the shop (AI-533)."""
    s, p = flying(_Mind())
    there, loot = _travel("Mages Guild Well", state="done"), pilot.Step({"type": "loot"}, "")
    p.plan = pilot.Plan("Get the ring.", [there, loot], journal=p._journal())
    s.cur = {**s.cur, "cell_id": "0000AA01", "cflags": 1}
    p._keep_place()
    assert there.state == "done" and there.place[0] == "0000AA01"
    s.cur = {**s.cur, "cell_id": "0000BB02"}
    p._keep_place()
    assert there.state == "open" and p.plan.open == [there, loot]


def test_a_door_she_has_gone_through_ends_the_place_before_it(flying):
    """rt_shara_08 went up through the second door of the hall, and "travel to the hall" was open again."""
    s, p = flying(_Mind())
    hall = _travel("Rending Halls", state="done")
    door = pilot.Step({"type": "go_to", "ref": "00056280"}, "")
    p.plan = pilot.Plan("Climb.", [hall, door, pilot.Step({"type": "go_to", "ref": "00056232"}, "")],
                        journal=p._journal())
    s.cur = {**s.cur, "cell_id": "00056199", "cflags": 1}
    p._keep_place()
    door.state, s.cur = "done", {**s.cur, "cell_id": "0005619B"}
    p._keep_place()
    assert hall.state == "done"


@pytest.mark.parametrize("hp, left", [(277.0, ["travel"]), (200.0, ["heal", "travel"])])
def test_healing_is_no_step_at_full_health_and_does_not_hide_the_place_she_is_in(
        flying, monkeypatch, hp, left):
    """rt_shara_08 went into the tower first, healed nothing there, and then left it to enter it again."""
    s, p = flying(_Mind())
    monkeypatch.setattr(pilot.care, "no_heal_now", lambda session: None)
    p.plan = pilot.Plan("Climb.", [pilot.Step({"type": "heal"}, ""), _travel("The Fury Spike"),
                                   _travel("Sigillum Sanguis")], journal=p._journal())
    p._settle({"interior": True, "place": "The Fury Spike", "hp": hp, "max_hp": 277.0})
    assert [x.action["type"] for x in p.plan.open] == left
    assert p.plan.open[-1].action["query"] == "Sigillum Sanguis"


def test_a_heal_that_silence_forbids_is_told_to_the_planner(flying, monkeypatch):
    """The plan of batch1_good_069 wanted it over and over (AI-853)."""
    s, p = flying(_Mind())
    monkeypatch.setattr(pilot.care, "no_heal_now", lambda session: "silenced")
    p.plan = pilot.Plan("On.", [pilot.Step({"type": "heal"}, ""), _travel("Vidkun")], journal=p._journal())
    p._settle({"hp": 200.0, "max_hp": 277.0})
    assert [x.action["type"] for x in p.plan.open] == ["travel"]
    assert "wait_hour" in " ".join(p.since_plan)


@pytest.mark.parametrize("why", ["unsafe", "effect_active", None])
def test_healing_is_offered_only_when_it_does_something(flying, monkeypatch, why):
    """rt_shara_45 chose it 24 times among eight enemies (AI-679)."""
    s, p = flying(_Mind())
    monkeypatch.setattr(pilot.care, "no_heal_now", lambda session: why)
    p.plan = pilot.Plan("Rest, then go.", [pilot.Step({"type": "heal"}, ""), _travel("Vidkun")],
                        journal=p._journal())
    rows = p._moves({"injury": {"missing_hp": 150}}, lambda a: a)
    assert any(row.action["type"] == "heal" for row in rows) == (why is None) and rows


def test_a_plan_does_not_protect_her():
    """It works only with an enemy close by, and then it is a move at hand (AI-678)."""
    plan, _, _ = pilot.read_plan({"strategy": "On.", "steps": [
        {"action": {"type": "protect"}, "why": ""}, {"action": {"type": "heal"}, "why": ""}]})
    assert [x.action["type"] for x in plan.steps] == ["heal"]


def test_the_step_after_the_next_is_offered_only_when_the_next_cannot_be_done(flying):
    s, p = flying(_Mind())
    p.plan = pilot.Plan("Rest, then go.", [pilot.Step({"type": "rest"}, ""), _travel("Vidkun"),
                                           _travel("Deetsan")], journal=p._journal())
    by_a_bed, in_world = _keys(p._moves({}, lambda a: a)), _keys(
        p._moves({}, lambda a: None if a["type"] == "rest" else a))
    assert "plan_1" in by_a_bed and "plan_2" not in by_a_bed
    assert "plan_2" in in_world and "plan_3" not in in_world


@pytest.mark.parametrize("why", ["nothing she wears needs it", None])
def test_a_later_step_with_nothing_to_do_is_not_offered(flying, monkeypatch, why):
    """The next step could not be done there, and she went through her pack with 24 clicks for a repair that
    nothing needed (AI-556). It stays open: a fight may come before its turn."""
    s, p = flying(_Mind())
    monkeypatch.setattr(pilot.RtPilot, "_sound", lambda self: why)
    mend = pilot.Step({"type": "repair"}, "")
    p.plan = pilot.Plan("Shop.", [pilot.Step({"type": "buy"}, ""), mend, _travel("Vidkun")],
                        journal=p._journal())
    rows = {m.key: m.action for m in p._moves({}, lambda a: None if a["type"] == "buy" else a)}
    assert rows["plan_2"] == ({"type": "travel", "query": "Vidkun"} if why else {"type": "repair"})
    assert mend.state == "open"


@pytest.mark.parametrize("unused, takers, first, states", [
    ({}, [], "plan_1", ["done", "done", "open"]),  # nothing left to sell: on to the next errand
    ({"Ruby": {}}, [{"ref": "0000BBBB", "name": "Tertia Viducia"}], "plan_1", ["done", "open", "open"]),
    ({"Ruby": {}}, [], "plan_2", ["done", "open", "open"])])  # nobody here buys it
def test_a_step_with_nothing_left_to_do_is_closed(flying, monkeypatch, unused, takers, first, states):
    """She stood in Borba's, and the next step was "travel to Borba's", then "sell" with nothing left to
    sell. She went in and out of the shop three times (AI-541)."""
    monkeypatch.setattr(pilot.market, "unused", lambda s: unused)
    monkeypatch.setattr(pilot.market, "takers", lambda s: takers)
    s, p = flying(_Mind(first))
    sell = pilot.Step({"type": "sell"}, "")
    p.plan = pilot.Plan("Sell.", [_travel("Borba's Goods"), sell, _travel("Llevana")], journal=p._journal())
    seen = {"place": "Borba's Goods", "interior": True, "nearby": [SMITH]}
    reply, _ = p.consult(seen, 1, "", nearby_refs={SMITH["ref"]})
    assert [x.state for x in p.plan.steps] == states
    if takers:  # to sell is to talk to the one who buys, and that carries out the step
        assert reply["action"] == {"type": "ask", "ref": SMITH["ref"]}
        p._hear({"last": {"result": {"outcome": "done", "sold": {"Ruby": 1}}}})
        p._judge()
        assert sell.state == "done"
    else:
        assert reply["action"] == {"type": "travel", "query": "Llevana"}


@pytest.mark.parametrize("known, there", [([{"name": "Great Welkynd Stone"}], False), ([], True)])
def test_a_quest_named_after_a_place_is_not_over_at_its_entrance(flying, monkeypatch, known, there):
    # batch1_knight_134 stood in the first hall of Miscarcand, and the stone lies in the last (AI-955)
    monkeypatch.setattr(pilot.quest_spots, "open_stages", lambda s: [(0x1E72E, "Miscarcand", 20)])
    monkeypatch.setattr(pilot.quest_things, "rows", lambda s, title: known)
    for more in (pilot.quest_spots, pilot.quest_uses):
        monkeypatch.setattr(more, "rows", lambda s, *title: [])
    _, p = flying(_Mind("plan_1"))
    seen = {"place": "Miscarcand", "interior": True}
    assert p._is_there(seen, "Miscarcand") is there
    assert p._is_there({**seen, "place": "Fort Irony"}, "Fort Irony")


@pytest.mark.parametrize("result, state, why", [
    ({"outcome": "done", "bought": {"Ectoplasm": 1}, "errand": {"Ectoplasm": "bought 1"}}, "done", None),
    ({"outcome": "done", "errand": {"Ectoplasm": "not on their shelves"}}, "failed", "not on their shelves"),
    ({"outcome": "nothing_new"}, "failed", "they did not trade")])
def test_what_the_plan_buys_is_bought_in_a_talk_with_the_merchant(flying, monkeypatch, result, state, why):
    """rt_life_50 stood before the alchemist, who had told all, and "buy Ectoplasm" was next. She went in and
    out of the shop for four minutes, and never opened the trade (AI-744)."""
    monkeypatch.setattr(pilot.market, "sellers", lambda s: [{"ref": SMITH["ref"], "name": "Claudette"}])
    s, p = flying(_Mind())
    p._told[SMITH["ref"]] = p._news(), 12.0  # and asked twice already
    s.cur["game_hour"] = 12.0
    p.lately.extend([(M.same({"type": "ask", "ref": SMITH["ref"]}), "nothing_new")] * 2)
    buy = pilot.Step({"type": "buy", "item": "Ectoplasm", "count": 1}, "")
    p.plan = pilot.Plan("Buy.", [buy, _travel("Margarte")], journal=p._journal())
    reply, _ = p.consult({"nearby": [SMITH]}, 1, "", nearby_refs={SMITH["ref"]})
    assert reply["action"] == {"type": "ask", "ref": SMITH["ref"]} and s.plan_buys == {"Ectoplasm": 1}
    p._hear({"last": {"action": "ask", "result": result}})
    p._judge()
    assert buy.state == state and (p._wish == f"a step failed: buy Ectoplasm 1 ({why})") is bool(why)


def test_a_merchant_who_has_no_more_of_it_is_not_asked_again(flying, monkeypatch):
    monkeypatch.setattr(pilot.market, "sellers", lambda s: [{"ref": SMITH["ref"], "name": "Ogier"}])
    monkeypatch.setattr(pilot.market, "sold_out", lambda s, *what: what == ("Ogier", "Ectoplasm"))
    s, p = flying(_Mind())
    p.plan = pilot.Plan("Buy.", [buy := pilot.Step({"type": "buy", "item": "Ectoplasm"}, "")],
                        journal=p._journal())
    assert p._settle({}) is None and buy.state == "failed" and "Ogier has no more" in p._wish


@pytest.mark.parametrize("batches, left", [([], ["travel"]), ([(10, {})], ["brew", "travel"])])
def test_brewing_is_no_step_without_a_batch(flying, monkeypatch, batches, left):
    """rt_shara_09 brewed all she had while the next plan was being written, and that one said "brew" too."""
    monkeypatch.setattr(pilot.chores, "recipes", lambda s, query: batches)
    s, p = flying(_Mind())
    p.plan = pilot.Plan("Brew.", [pilot.Step({"type": "brew"}, ""), _travel("Jauffre")], journal=p._journal())
    p._settle({})
    assert [x.action["type"] for x in p.plan.open] == left


@pytest.mark.parametrize("state, hp, why, left", [
    ("building", 100, "Sleep now: Intelligence, Strength", ["fast_travel"]),
    ("waiting", 100, "Sleep now: Intelligence, Strength", ["travel", "fast_travel"]),
    ("building", 60, "Sleep for the level and to heal", ["travel", "fast_travel"]),
    ("building", 100, "Sleep on the Bloated Float, as the quest says", ["travel", "fast_travel"])])
def test_she_goes_to_bed_for_a_level_only_while_one_is_waiting(flying, monkeypatch, state, hp, why, left):
    """rt_shara_09 had slept, and its plans sent it to bed twice more (AI-566)."""
    monkeypatch.setattr(pilot.leveling, "plan", lambda saved: {"state": state})
    s, p = flying(_Mind())
    bed = pilot.Step({"type": "travel", "query": "bed"}, why)
    p.plan = pilot.Plan("On.", [bed, pilot.Step({"type": "fast_travel", "query": "Bruma"}, "")])
    p._settle({"hp": hp, "max_hp": 100})
    assert [x.action["type"] for x in p.plan.open] == left


def _go(place, kind="travel"):
    return {"action": {"type": kind, "query": place}, "why": ""}


ASK, BREW = {"action": {"type": "ask", "query": "Modryn Oreyn"}, "why": ""}, {
    "action": {"type": "brew"}, "why": ""}
GATHER = {"action": {"type": "gather"}, "why": "Collect the plants near here before leaving."}


@pytest.mark.parametrize("done, new, left", [
    # She slept meanwhile, and the new plan begins with it
    ([_go("bed")], [_go("bed"), ASK], [1]),
    # She has flown away from where the new plan begins, and the plan flies there too
    ([_go("Bruma", "fast_travel")], [ASK, BREW, _go("Bruma"), _go("Jauffre")], [3]),
    # One house further in the same town: the steps before it are still worth the way back
    ([_go("Sabine Laul")], [ASK, _go("Sabine Laul"), BREW], [0, 1, 2]),
    # She has walked on from the plants that the new plan begins with. She can brew where she is
    ([_go("Fighters Guild")], [GATHER, BREW, _go("Fighters Guild"), _go("bed")], [1, 3]),
    ([_go("Fighters Guild")], [GATHER, ASK, _go("Fighters Guild")], [0, 1, 2]),
    # Done once, and wanted twice
    ([BREW], [BREW, _go("Bruma"), BREW], [1, 2]),
    ([], [_go("bed"), ASK], [0, 1]),
])
def test_what_she_did_while_the_plan_was_written_is_no_step_of_it(flying, done, new, left):
    gate = threading.Event()
    planner = _Planner({"strategy": "On.", "steps": new})
    write = planner.plan
    planner.plan = lambda *a: gate.wait(5) and write(*a)
    s, p = flying(_Mind(), planner)
    p.plan = pilot.Plan("Before.", [pilot.Step(x["action"], "") for x in done] or [_travel("Inn")],
                        journal=p._journal())
    p._wish = "a step failed"
    p._wake_planner({}, 5)
    for x in p.plan.steps[:len(done)]:
        x.state = "done"
    gate.set()
    assert p.planning.done.wait(5)
    p._take_plan(9)
    assert p.plan.strategy == "On." and [
        n for n, x in enumerate(p.plan.steps) if x.state == "open"] == left
    # The planner hears what was left behind
    assert len(p.since_plan) == {(3,): 2, (1, 3): 1}.get(tuple(left), 0)


@pytest.mark.parametrize("steps, again", [([_go("Skingrad")], False), ([], True)])
def test_an_answer_waits_for_the_next_plan_while_there_is_something_to_do(flying, steps, again):
    """rt_life_47: 13 of 62 plans were asked for because an answer was there, and nearly all were the plan
    before once more (AI-721)."""
    ask = [{"topic": "guide", "query": "Seeking Your Roots"}]
    s, p = flying(_Mind(), planner := _Planner(
        {"strategy": "On.", "steps": steps, "look_up": ask}, {"strategy": "Now.", "steps": [_go("Bravil")]}))
    p.plan = pilot.Plan("Before.", [_travel("Erthor")], journal=p._journal())
    read = []
    p._look_up = lambda wants: read.extend(wants)
    p._wish = "a step failed"
    p._wake_planner({}, 5)
    assert p.planning.done.wait(5)
    p._take_plan(7)
    assert read == ask  # it is read either way
    p._plan_after = 0.0 if again else p._plan_after
    p._wake_planner({}, 7)
    assert (planner.asked[-1] == "what you asked to look up is there") is again
    assert len(planner.asked) == 1 + again


@pytest.mark.parametrize("hp, reply, expects_gate", [
    (
        460,
        {"strategy": "Enter the Great Gate.", "steps": [
            {"action": {"type": "travel", "query": "0002756E", "past_enemies": True}, "why": "Save Martin"},
        ]},
        True,
    ),
    (
        250,
        {"strategy": "Enter the Great Gate.", "steps": [
            {"action": {"type": "travel", "query": "0002756E", "past_enemies": True}, "why": "Save Martin"},
        ]},
        True,
    ),
    (250, Decision(reply=None, error="driver_error"), False),
])
def test_nobody_runs_from_what_the_quest_has_just_asked_for(
    flying, monkeypatch, hp, reply, expects_gate
):
    """After a journal move-on, keep the game running live (never calling stand_still) while awaiting the new
    plan regardless of HP, falling back to old rows only if the planner fails or times out."""
    log = {"Defense of Bruma": "Protect Martin until the Great Gate opens."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    planner = _Planner(reply)
    orig_plan = planner.plan

    def delayed(*args):
        time.sleep(0.08)
        return orig_plan(*args)

    planner.plan = delayed
    s, p = flying(_Mind(), planner)
    monkeypatch.setattr(p, "_foes", lambda: True)
    held: list[bool] = []
    s.stand_still = lambda *, paused=False: held.append(paused)
    p.plan = pilot.Plan("Hold the line beside Martin.", [
        pilot.Step({"type": "attack", "ref": "FF005224"}, "guard Martin"),
    ], turn=1, journal=p._journal())
    p._patience = 0.0
    p._plan_after = 0.0
    log["Great Gate"] = "The Great Gate has opened! I must enter it at once."
    foe = {"ref": "FF005224", "type": "CREA", "name": "Storm Atronach", "dist": 137.0, "hostile": True}
    seen = {
        "hp": hp,
        "max_hp": 500,
        "nearby": [foe],
        "situation": {
            "hostiles": [foe],
            "options": [{
                "id": "survey_road_escape",
                "summary": "Survey road to Bruma",
                "action": {"type": "survey", "query": "path to Bruma"},
            }],
        },
    }
    action, _ = p.consult(seen, 5, "", nearby_refs={foe["ref"]})
    assert held == []
    assert len(s.held) >= 1 and all(phase == "think" and not h for phase, h, _ in s.held)
    if expects_gate:
        assert action["action"] == {"type": "travel", "query": "0002756E", "past_enemies": True}
    else:
        assert action["action"]["type"] != "travel"
        assert p._plan_failed is True


def test_the_planner_hears_what_happened_while_it_wrote_and_what_people_said(flying):
    """Erthor told Mazgra they would not move before the last creature was dead. The plan that came just then
    wiped it out, and the next one sent her home to report the rescue (AI-587)."""
    plan = {"strategy": "On.", "steps": [_go("Skingrad")]}
    s, p = flying(_Mind(), planner := _Planner(plan, plan))
    p.plan = pilot.Plan("Before.", [_travel("Erthor")], journal=p._journal())
    p.since_plan, p._wish = ["attack Zombie -> killed"], "a step failed"
    p._wake_planner({}, 5)
    assert p.planning.done.wait(5)
    p._doing = ("ask Erthor", "ask", None)
    p._hear({"last": {"action": "ask", "result": {
        "outcome": "greeting_only", "speaker": {"ref": "0002D743"}, "greeting": ["I don't dare move."]}}})
    p._judge(6)
    p._take_plan(7)
    assert p.plan.strategy == "On."
    assert p.since_plan == ["ask Erthor -> greeting_only, and said: I don't dare move."]
    p._doing = ("gather", "gather", None)
    p._hear({"last": {"action": "gather", "result": {"outcome": "done"}}})
    p._judge(8)
    assert p.since_plan[-1] == "gather -> done"
    p._wish, p._plan_after, p.plan.turn = "a step failed", 0.0, -99
    p._wake_planner({}, 9)
    assert p.planning.done.wait(5)
    assert "I don't dare move." in json.dumps(planner.told[-1]["since_that_plan"])


def test_what_was_said_around_her_reaches_both_models_once(flying):
    # "Wait here with the Emperor." came during a step that needed no model (AI-760).
    plan = {"strategy": "On.", "steps": [_go("Skingrad")]}
    mind = _Mind()
    s, p = flying(mind, planner := _Planner(plan, plan))
    old, new = "Better not close this one.", "Wait here with the Emperor."
    s._t_ms = lambda: 100_000
    s.overheard.lines.extend([(5_000, old), (95_000, new)])
    p._wake_planner({"heard": ["Halt!"]}, 1)
    assert p.planning.done.wait(5) and planner.told[0]["said_around_her_since_then"] == [old, new]
    p._take_plan(2)
    _, alone = flying(mind)
    alone.session.overheard, alone.session._t_ms = s.overheard, s._t_ms
    alone.consult({"nearby": [DOOR]}, 3, "", nearby_refs={DOOR["ref"]})
    assert new in mind.asked[0][0] and old not in mind.asked[0][0]  # what is long past is for the plan
    s._t_ms = lambda: 200_000
    p._wish, p._plan_after, p.plan.turn = "a step failed", 0.0, -99
    p._wake_planner({}, 9)
    assert p.planning.done.wait(5) and "said_around_her_since_then" not in planner.told[-1]


def test_a_locked_drawer_is_told_and_not_tried_again(flying, monkeypatch):
    """rt_life_07 stood at Falcar's drawers. "Travel" was done each time, and she set out for them again."""
    s, p = flying(_Mind())
    p.plan = pilot.Plan("On.", [_travel("Cheydinhal Recommendation"), _travel("Bruma")], journal=p._journal())
    p._doing = ("travel Cheydinhal Recommendation", "travel", p.plan.steps[0])
    p._hear({"last": {"action": "travel", "result": {"outcome": "arrived"}}})
    p._hear({"last": {"action": "loot", "result": {
        "outcome": "locked", "took": {}, "skipped": {"locked": 1}, "hint": "It is locked. You carry 0."}}})
    p._judge(6)
    assert p.since_plan == ["travel Cheydinhal Recommendation -> locked: It is locked. You carry 0."]
    assert p.plan.steps[0].tries == 1 and "(locked)" in p._wish
    monkeypatch.setattr(pilot.quest_things, "locked_away", lambda session, title: (
        "It is locked." if title.startswith("Cheydinhal") else None))
    assert [p._in_vain(step, {}) for step in p.plan.steps] == ["It is locked.", None]


def test_the_planner_hears_why_a_search_brought_nothing(flying):
    """Jeanne's desk: "Somebody sees you here, so you left it. Come back at night" never reached the plan."""
    s, p = flying(_Mind())
    p.plan = pilot.Plan("On.", [_travel("Bruma Recommendation")], journal=p._journal())
    p._doing = ("travel Bruma Recommendation", "travel", p.plan.steps[0])
    p._hear({"last": {"action": "loot", "result": {
        "outcome": "done", "took": {}, "skipped": {"watched": 1}, "hint": "Come back at night."}}})
    p._judge(6)
    assert p.since_plan == ["travel Bruma Recommendation -> found_nothing: Come back at night."]
    assert p.plan.steps[0].state == "open" and p.plan.steps[0].tries == 1


@pytest.mark.parametrize("in_menu, left", [(False, [2]), (True, [0, 1, 2])])
def test_a_plan_made_during_a_talk_does_not_go_on_with_it_afterwards(flying, in_menu, left):
    """rt_shara_09 had asked Jauffre and Martin. The plan began with both, and she went out and in again."""
    s, p = flying(_Mind(), _Planner({"strategy": "On.", "steps": [
        {"action": {"type": "ask"}, "why": ""}, ASK, _go("Chorrol", "fast_travel")]}))
    p.plan = pilot.Plan("Before.", [pilot.Step(ASK["action"], "")], journal=p._journal())
    p._wish = "a step failed"
    p._wake_planner({"menu": {"kind": "dialogue"}}, 5)
    p.plan.steps[0].state = "done"
    assert p.planning.done.wait(5)
    p._take_plan(9, {"menu": {"kind": "dialogue"}} if in_menu else {})
    assert [n for n, x in enumerate(p.plan.steps) if x.state == "open"] == left


REPAIR, PORTER = {"action": {"type": "repair"}, "why": ""}, {
    "action": {"type": "ask", "ref": "0006C615"}, "why": ""}
RASHEDA = {"action": {"type": "ask", "query": "Rasheda"}, "why": ""}


@pytest.mark.parametrize("place, new, order", [
    # She stands at the smith's already: the porter in the street can wait
    ("Fire and Steel", [PORTER, _go("Fire and Steel"), RASHEDA, REPAIR, _go("Inn")], [1, 2, 3, 0, 4]),
    ("Fire and Steel", [_go("Inn"), ASK, _go("Fire and Steel"), REPAIR, ASK], [2, 3, 0, 1, 4]),
    # Somewhere else, or here for a talk only: the order is the planner's
    ("Inn", [PORTER, _go("Fire and Steel"), RASHEDA, REPAIR], [0, 1, 2, 3]),
    ("Fire and Steel", [PORTER, _go("Fire and Steel"), RASHEDA], [0, 1, 2]),
    # What she must fetch first
    ("Fire and Steel", [PORTER, _go("Fire and Steel"), {**REPAIR, "needs": "the broken sword"}], [0, 1, 2]),
    # Nothing before it leads out
    ("Fire and Steel", [BREW, _go("Fire and Steel"), REPAIR], [0, 1, 2]),
])
def test_the_business_of_the_shop_she_is_in_comes_first(flying, place, new, order):
    s, p = flying(_Mind(), _Planner({"strategy": "On.", "steps": new}))
    p.plan = pilot.Plan("Before.", [_travel("Chapel")], journal=p._journal())
    p._wish = "a step failed"
    p._wake_planner({}, 5)
    assert p.planning.done.wait(5)
    p._take_plan(9, {"interior": True, "place": place})
    assert [x.action for x in p.plan.steps] == [new[n]["action"] for n in order]


def test_a_plan_is_taken_over_between_two_moves(flying):
    """A walk that is under way belongs to the plan before, and is done when she arrives."""
    s, p = flying(_Mind(), _Planner({"strategy": "On.", "steps": [_go("Inn"), _go("Bruma")]}))
    inn = _travel("Inn")
    p.plan = pilot.Plan("Before.", [inn, _travel("Chapel")], journal=p._journal())
    p._doing, p._wish = ("travel Inn", "travel", inn), "a step failed"
    p._wake_planner({}, 5)
    assert p.planning.done.wait(5)
    p._hear({"last": {"action": "travel", "result": {"outcome": "arrived"}}})
    assert p.plan.strategy == "Before."
    reply, _ = p.consult({"nearby": []}, 8, "")
    assert reply["action"] == {"type": "travel", "query": "Bruma"}


def test_a_plan_that_goes_well_does_not_grow_old(flying):
    s, p = flying(_Mind(), _Planner())
    p.plan = pilot.Plan("On.", [_travel("Inn"), _travel("Bruma")], turn=10, journal=p._journal())
    assert p._why_plan({}, 24) is None and p._why_plan({}, 25) == "the plan is old"
    p._doing, p._ends = ("travel Inn", "travel", p.plan.steps[0]), ["arrived"]
    p._judge(24)
    assert p._why_plan({}, 38) is None and p._why_plan({}, 39) == "the plan is old"


def test_a_way_that_was_only_looked_up_is_not_walked(flying):
    """Llevana was found on the map, the walk did not begin, and the step passed for done. Shara went to the
    castle first and all the way back (AI-542)."""
    s, p = flying(_Mind("plan_1", "found_0"))
    step = _travel("Llevana Nedaren")
    p.plan = pilot.Plan("Tell her.", [step, _travel("Garrus")], journal=p._journal())
    p.consult({}, 1, "", nearby_refs=set())
    p._hear({"last": {"result": {"outcome": "searched"}}})
    seen = {"survey_query": "Llevana Nedaren", "survey": [
        {"i": 0, "name": "Llevana Nedaren", "dist": 5611}, {"i": 1, "name": "Wooden Door", "dist": 9}]}
    p.consult(seen, 2, "", nearby_refs=set(), n_options=2)
    assert (step.state, step.tries) == ("open", 1)
    p._hear({"last": {"result": {"outcome": "arrived"}}})
    p._judge()
    assert step.state == "done" and p.plan.open[0].action["query"] == "Garrus"


def test_nobody_spoke_is_the_end_of_listening_and_no_failure(flying):
    s, p = flying(_Mind("plan_1"))
    p.plan = pilot.Plan("Listen.", [pilot.Step({"type": "listen"}, "")], journal=p._journal())
    p.consult({}, 1, "", nearby_refs=set())
    p._hear({"last": {"result": {"outcome": "quiet"}}})
    p._judge()
    assert p.plan.steps[0].state == "done" and not p._wish


@pytest.mark.parametrize("left, offered", [((), False), (({"i": 0, "label": "Accuse"},), True)])
def test_who_has_said_it_all_is_not_asked_on(flying, monkeypatch, left, offered):
    """Chanel's question was answered. "Ask about everything new here" and the plan's own `ask` brought it
    back, one after the other, until the session stalled (AI-778)."""
    monkeypatch.setattr(pilot.talk, "topics", lambda s, menu, ref, asked: list(left))
    s, p = flying(_Mind("pick_1"))
    p.plan = pilot.Plan("Ask Chanel.", [pilot.Step({"type": "ask", "ref": "0002BA87"}, "")],
                        journal=p._journal())
    rows = [{"i": 0, "label": "Accuse"}, {"i": 1, "label": "Goodbye"}]
    s.cur["mode"] = 2
    p.consult({"mode": "menu", "menu": {"kind": "dialogue", "options": rows}}, 1, "", nearby_refs=set(),
              n_options=2)
    keys = set(s.driver.decision.asked[-1][1])
    assert {"pick_0", "pick_1"} <= keys and bool(keys & {"ask_all", "plan_1"}) is offered


def test_a_talk_is_left_with_goodbye_where_there_is_one():
    rows = [{"i": 0, "label": "Rumors"}, {"i": 1, "label": "Goodbye"}]
    talk = {"menu": {"kind": "dialogue", "options": rows}}
    assert _keys(M.listed(talk)) == ["ask_all", "pick_0", "pick_1"]


@pytest.mark.parametrize("hour, waits", [(6.6, False), (9.04, False), (2.8, True), (11.0, True)])
def test_an_hour_that_has_just_begun_is_not_waited_for(flying, hour, waits):
    """Written at three, carried out at nine: "wait until six" cost her a day (AI-543)."""
    s, p = flying(_Mind("plan_1"))
    s.cur["game_hour"] = hour
    p.plan = pilot.Plan("Watch her.", [pilot.Step({"type": "wait_hour", "until": 6}, ""), _travel("Gunder")],
                        journal=p._journal())
    action = p.consult({}, 1, "", nearby_refs=set())[0]["action"]
    assert action["type"] == ("wait_hour" if waits else "travel")


@pytest.mark.parametrize("written, hour, until, waits", [
    ((1.8, 100.0), 1.9, 23, True), ((1.8, 100.0), 1.9, 0, True),  # tonight (AI-952)
    ((1.8, 100.0), 1.9, 1, False),  # it is that hour
    ((22.0, 96.0), 1.9, 23, False),  # it came while the plan was being carried out
])
def test_an_hour_over_before_the_plan_was_written_is_the_next_one(flying, written, hour, until, waits):
    s, p = flying(_Mind("plan_1"))
    s.cur["game_hour"], s._stash = hour, {"hours": 100.1}
    p.plan = pilot.Plan("Watch.", [pilot.Step({"type": "wait_hour", "until": until}, ""), _travel("Gunder")],
                        journal=p._journal(), clock=written)
    action = p.consult({}, 1, "", nearby_refs=set())[0]["action"]
    assert action["type"] == ("wait_hour" if waits else "travel")


def test_the_map_took_her_there(flying):
    """"Travelled" passed for a failure, and each journey brought a new plan (AI-543)."""
    s, p = flying(_Mind("plan_1", "plan_1"))
    steps = [pilot.Step({"type": "fast_travel", "query": "Skingrad"}, ""), _travel("Cursed Mine")]
    p.plan = pilot.Plan("Go.", steps, journal=p._journal())
    for turn in (1, 2):
        p.consult({}, turn, "", nearby_refs=set())
        p._hear({"last": {"result": {"outcome": "travelled"}}})
    p._judge()
    assert (
        [x.state for x in steps] == ["done", "open"]
        and not steps[1].tries
        and p._wish == pilot.LAST_STEP
    )


@pytest.mark.parametrize("place, state", [("A Strange Door", "done"), ("Pell's Gate", "open")])
def test_the_place_she_named_is_reached_with_the_map(flying, place, state):
    """"Travel Strange Door" stayed open at A Strange Door, and led her out of it again (AI-910)."""
    _, p = flying(_Mind("plan_1"))
    steps = [_travel("Strange Door"), _travel("Haskill")]
    p.plan = pilot.Plan("Go.", steps, journal=p._journal())
    p._doing = "travel Strange Door", "travel", steps[0]
    p._hear({"last": {"action": "travel", "result": {"outcome": "travelled", "place": place}}})
    p._judge()
    assert [x.state for x in steps] == [state, "open"] and not p._wish


def test_a_hall_under_another_name_is_where_she_is(flying):
    s, p = flying(_Mind("plan_1"))
    s.world = SimpleNamespace(in_town=lambda name: ("Mages' Guild", "0002E545") if "Mages" in name else None)
    s.cur["cell_id"] = "0x0002E545"
    p.plan = pilot.Plan("Supplies.", [_travel("Cheydinhal Mages Guild"), _travel("Deetsan")],
                        journal=p._journal())
    p.consult({"place": "Mages' Guild", "interior": True}, 1, "", nearby_refs=set())
    assert [x.state for x in p.plan.steps] == ["done", "open"]


def test_what_she_has_searched_is_not_offered():
    chest = {"ref": "0000DDDD", "type": "CONT", "name": "Chest", "dist": 90.0}
    body = {**BANDIT, "dead": True, "hostile": False}
    seen = {"nearby": [chest, body]}
    assert _keys(M.listed(seen)) == ["open_Chest_0000DDDD", "loot_Bandit_0000AAAA"]
    assert _keys(M.listed(seen, emptied={"0000DDDD"})) == ["loot_Bandit_0000AAAA"]


def test_news_in_the_journal_brings_a_plan_at_once(flying, monkeypatch):
    """The rest between two plans held it back, and she walked across Skingrad for nothing (AI-543)."""
    planner = _Planner({"strategy": "Watch her.", "steps": []}, {"strategy": "Again.", "steps": []})
    s, p = flying(_Mind(), planner)
    steps = [_travel("Glarthir"), pilot.Step({"type": "ask", "topic": "Paranoia"}, "")]
    p.plan = pilot.Plan("Meet him.", steps, turn=1, journal=p._journal())
    p._plan_after = time.monotonic() + 60
    p.consult({}, 2, "", nearby_refs=set())
    assert p.planning is None
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: {"Paranoia": "watch her"})
    p._plan_failed = True
    p.consult({}, 3, "", nearby_refs=set())
    assert p.planning is None  # the last call failed: that rest holds
    p._plan_failed = False
    p.consult({}, 4, "", nearby_refs=set())
    assert planner.asked == [pilot.MOVED_ON] and p._asked[1] == pilot.MOVED_ON


def test_where_the_journal_sends_her_comes_before_the_rest_of_the_fight(flying, monkeypatch):
    """The gate stood open, that step was the fourth of the plan, and she fled to Chorrol (AI-683)."""
    s, p = flying(_Mind())
    log = {"Defense of Bruma": "The third gate is open."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: dict(log))
    fight = [pilot.Step({"type": "attack", "ref": "FF003684", "style": "tactical"}, "Near Martin."),
             pilot.Step({"type": "heal"}, "For the next.")]
    gate = _travel("Great Gate")

    def first(*steps):
        for x in steps:
            x.state = "open"
        p.plan = pilot.Plan("Protect Martin.", list(steps), journal=before)
        return next(m.action for m in p._moves({}, lambda a: a) if m.key == "plan_1")

    before, p._foes = p._journal(), lambda: True
    assert first(*fight, gate) == fight[0].action
    log["Great Gate"] = "The Great Gate has opened! I must enter it at once."
    assert first(*fight, gate) == {**gate.action, "past_enemies": True}
    assert [x.state for x in fight] == ["done", "done"] and "sent her on" in p.since_plan[-1]
    assert p._stands_for[pilot.M.same({**gate.action, "past_enemies": True})] is gate
    log["Leyawiin Recommendation"] = "I should look for the amulet."  # its title is no place (AI-771)
    assert first(*fight, _travel("Leyawiin Recommendation")) == fight[0].action
    del log["Leyawiin Recommendation"]
    assert first(*fight, gate) == {**gate.action, "past_enemies": True}
    p.plan = pilot.Plan("Enter it.", [gate], journal=p._journal())  # the new plan, which knows of it
    assert p._moves({}, lambda a: a)[0].action["past_enemies"]
    loot = pilot.Step({"type": "loot"}, "The key.")
    assert first(fight[0], loot, gate) == fight[0].action  # more than a fight lies before it
    p._foes = lambda: False
    assert first(*fight, gate) == fight[0].action  # nobody about: the new plan decides
    assert first(gate) == gate.action


def test_where_the_quest_points_now_comes_first_when_the_plan_has_no_step_for_it(flying, monkeypatch):
    """Four plans before Bruma knew only foes and Martin. He died while the next one was written."""
    s, p = flying(_Mind())
    log = {"Defense of Bruma": "I must protect Martin until the Great Gate opens."}
    aims = {0x1E745: "Defense of Bruma"}  # Martin, who is at her side
    monkeypatch.setattr(pilot.quest_spots, "aimed_at", lambda s: aims)
    s.cur["nearby"] = [{"ref": "0x0001E745", "ft": 35, "pos": [90, 0, 0]}]
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: dict(log))
    foes = [True]
    p._foes = lambda: bool(foes)
    fight = pilot.Step({"type": "attack", "ref": "FF003684", "style": "tactical"}, "Near Martin.")
    stay = pilot.Step({"type": "follow", "ref": "0001E745"}, "Guard him.")

    def first():
        return next((m for m in p._moves({}, lambda a: a) if m.key == "plan_1"), None)

    p.plan = pilot.Plan("Protect Martin.", [fight, stay], journal=p._journal())
    assert first().action == fight.action
    log["Allies for Bruma"] = "Bruma has all the help it can get."
    log["Defense of Bruma"] = "I must keep Martin alive until the Great Gate of Oblivion has opened."
    assert first().action == fight.action  # it names a place, but is about him, and he is here
    log["Great Gate"] = "The Great Gate has opened! I must enter it at once."
    aims[0x31B02] = "Great Gate"
    run = first()
    assert run.action == {"type": "travel", "query": "Great Gate", "past_enemies": True}
    assert "I must enter it at once" in run.text and fight.state == stay.state == "open"
    assert first().action == run.action and len(p.plan.steps) == 3
    foes.clear()
    p.plan.steps[0].state = "done"
    assert not first() and fight.state == stay.state == "done"  # she is in, and nothing calls her back
    assert len(p.plan.steps) == 3


def test_a_step_with_a_person_who_is_not_near_begins_with_the_way_to_them(flying):
    """"Ask 0002D743" fell off the list once Erthor was two rooms away, and she left without him (AI-545)."""
    s, p = flying(_Mind("plan_1", "plan_1"))
    s.name_of = lambda ref, base: "Erthor"
    ask = pilot.Step({"type": "ask", "ref": "0002D743"}, "He should agree now.")
    p.plan = pilot.Plan("Get him out.", [ask, _travel("Adrienne")], journal=p._journal())
    assert p.consult({}, 1, "", nearby_refs=set())[0]["action"] == {"type": "travel", "query": "Erthor"}
    for end in ("searched", "arrived"):  # `onward` does not ask him twice in one hour
        p._hear({"last": {"result": {"outcome": end}}})
    here = {"nearby": [{**SMITH, "ref": "0002D743", "name": "Erthor"}]}
    assert p.consult(here, 2, "", nearby_refs={"0002D743"})[0]["action"] == ask.action
    p._hear({"last": {"result": {"outcome": "done"}}})
    p._judge()
    assert ask.state == "done"


def test_a_step_with_one_of_two_namesakes_is_not_done_with_the_other(flying):
    """There are two called Bruma Jailor. The plan said which, and the other one was asked (AI-839)."""
    s, p = flying(_Mind("plan_1", "plan_1"))
    s.name_of, s.world = lambda ref, base: "Bruma Jailor", SimpleNamespace(how_many=lambda name: 2)
    ask = pilot.Step({"type": "ask", "ref": "000549B2"}, "May she see the prisoner?")
    p.plan = pilot.Plan("See the prisoner.", [ask, _travel("Adrienne")], journal=p._journal())
    reply = p.consult({}, 1, "", nearby_refs=set())[0]
    assert reply["action"] == {"type": "travel", "query": "000549B2"} and "Bruma Jailor" in reply["why"]
    for ref, state in (("000549B3", "open"), ("000549B2", "done")):
        p._doing = ("travel", "travel", ask)
        p._ends = []
        p._hear({"last": {"action": "travel", "result": {"outcome": "arrived"}}})
        p._hear({"last": {"action": "ask", "result": {"outcome": "done", "speaker": {"ref": ref}}}})
        p._judge()
        assert ask.state == state


@pytest.mark.parametrize("result", [
    {"outcome": "seated"},
    {"outcome": "choice", "speaker": {"ref": "000133D4", "name": "Haskill"}, "greeting": ["Yes?"]},
])
def test_she_has_sat_down_once_she_sits(flying, result):
    """It counted as a try that failed, and batch1_neutral_117 took three chairs in a row (AI-905)."""
    s, p = flying(_Mind())
    sit = pilot.Step({"type": "sit", "ref": "000133D4"}, "He offers a seat.")
    p.plan = pilot.Plan("Hear Haskill.", [sit, _travel("Adrienne")], journal=p._journal())
    p._doing = ("sit 000133D4", "sit", sit)
    p._hear({"last": {"action": "sit", "result": result}})
    p._judge()
    assert sit.state == "done" and "a step failed" not in (p._wish or "")
    assert bool(p._talk) is ("speaker" in result)


def test_whoever_is_somewhere_else_has_a_name_by_the_reference_alone():
    """"Ask 00035743" was Azzan, who had just left the room. That step was no move then, and rt_life_49
    went on to the shopkeeper whom Azzan was to tell her about (AI-733)."""
    s = SimpleNamespace(names={}, names_index=SimpleNamespace(name_of=lambda ref, base: None),
                        world=SimpleNamespace(person={0x35743: ("Azzan", "Anvil")}.get))
    assert PlaySession.name_of(s, "00035743", None) == "Azzan"
    assert PlaySession.name_of(s, "00035744", None) is None
    assert PlaySession.name_of(s, "00035743", "00012345") is None


def test_the_step_behind_one_that_cannot_be_done_is_no_matter_of_course(flying):
    s, p = flying(_Mind())
    s.name_of = lambda ref, base: None
    p.plan = pilot.Plan("Ask first.", [pilot.Step({"type": "ask", "ref": "00035743"}, "For the contract."),
                                       _travel("Norbert Lelles")], journal=p._journal())
    p.minds = SimpleNamespace(planner=object(), decision=p.minds.decision)
    allowed = lambda a: None if a["type"] == "ask" else a  # noqa: E731
    rows = p._moves({"nearby": []}, allowed)
    assert rows[0].key == "plan_2" and p._obvious({"hp": 9, "max_hp": 9}, rows) is None
    p.plan.steps[0].state = "done"
    rows = p._moves({"nearby": []}, allowed)
    assert rows[0].key == "plan_1" and p._obvious({"hp": 9, "max_hp": 9}, rows) is rows[0]


def test_she_turns_on_the_one_at_her_heels_without_a_question(flying, monkeypatch):
    # batch1_knight_048: each bite started the question anew, and 90 of 140 health were gone by then (AI-824)
    s, p = flying(_Mind("quest_1"))
    wolf = {"ref": "FF003364", "type": "CREA", "name": "Clannfear", "dist": 200, "hostile": True}
    seen, at = {"nearby": [wolf, {**wolf, "ref": "FF003373", "name": "Scamp"}]}, {"ref": "FF003364"}
    monkeypatch.setattr(pilot.heels, "chaser", lambda session, *a: at)
    reply, dec = p.consult(seen, 1, "", nearby_refs={"FF003364", "FF003373"})
    assert reply["action"]["type"] == "attack" and reply["action"]["ref"] == "FF003364"
    assert dec["source"] == "obvious" and not s.held  # no second went by
    at = None
    assert p.consult(seen, 2, "", nearby_refs={"FF003364", "FF003373"})[1]["source"] == "decision"


def test_what_was_looked_up_for_an_older_plan_is_off_the_list(flying):
    s, p = flying(_Mind())
    seen = {"survey_query": "Adrienne", "survey": [{"i": 0, "name": "Adrienne", "dist": 9000}]}
    p.plan = pilot.Plan("Report.", [_travel("Adrienne")], journal=p._journal())
    assert "found_0" in _keys(p._moves(seen, lambda a: a))
    p.plan = pilot.Plan("Get him out.", [_travel("Erthor")], journal=p._journal())
    assert "found_0" not in _keys(p._moves(seen, lambda a: a))
    p._sought = "Adrienne"  # she has just looked for her on her own
    assert "found_0" in _keys(p._moves(seen, lambda a: a))


def test_what_was_just_found_is_not_looked_for_again(flying):
    """rt_life_01 looked for the same shaman three times running, with the list before her (AI-572)."""
    s, p = flying(_Mind())
    look, go = pilot.Step({"type": "survey", "query": "Shaman"}, ""), _travel("shaman")
    p.plan = pilot.Plan("Get the crystal.", [look, go, _travel("Nexus")], journal=p._journal())
    seen = {"survey_query": "Shaman", "last": {"action": "survey", "result": {"outcome": "searched"}},
            "survey": [{"i": 0, "name": "Shaman", "dist": 9000},
                       {"i": 1, "name": "Shaman", "dist": 90, "dead": True}]}
    rows = p._moves(seen, lambda a: a)
    assert look.state == "done" and go.state == "open"
    assert "found_0" in _keys(rows) and not any(k.startswith("plan_") for k in _keys(rows))
    assert [", who is dead" in r.text for r in rows if r.key.startswith("found_")] == [False, True]
    assert p._stands_for[M.same({"type": "travel", "option": 0})] is go
    # Nothing on that list can be walked to: the plan's own step is still there. And so it is later on.
    assert "plan_1" in _keys(p._moves(seen, lambda a: None if "option" in a else a))
    later = {**seen, "last": {"action": "attack", "result": {"outcome": "killed"}}}
    assert "plan_1" in _keys(p._moves(later, lambda a: a))


def test_what_a_shut_gate_bars_is_not_offered(flying, monkeypatch):
    s, p = flying(_Mind())
    go = pilot.Step({"type": "go_to", "ref": DOOR["ref"]}, "Another pad.")
    p.plan = pilot.Plan("On.", [go, _travel("Nexus")], journal=p._journal())
    monkeypatch.setattr(pilot.levers, "doors_off", lambda s: {DOOR["ref"]})
    seen = {"nearby": [DOOR], "survey_query": "Nexus", "survey": [
        {"i": 0, "name": "Nexus", "dist": 900, "shut_off": "by the Metal Gate"},
        {"i": 1, "name": "Nexus", "dist": 9000}]}
    keys = _keys(p._moves(seen, lambda a: a))
    assert go.state == "done" and "shut gate" in p.since_plan[-1]
    assert "found_1" in keys and "found_0" not in keys and not any(k.startswith("door_") for k in keys)
    # On another level without a known way: not at hand, and the search result says so.
    assert M.listed({"nearby": [{**DOOR, "no_way": True}]}) == []
    row, = M.listed({"survey_query": "Nexus", "survey": [{"i": 0, "name": "Nexus", "no_way": "no way"}]})
    assert "(no way)" in row.text


def test_what_only_sounds_like_the_one_behind_a_gate_is_no_help(flying):
    """Sheogorath was behind the way out, and she went to the book Myths of Sheogorath six times (AI-584)."""
    s, p = flying(_Mind())
    p.plan = pilot.Plan("Report.", [go := _travel("Sheogorath")], journal=p._journal())
    book = {"i": 0, "name": "Myths of Sheogorath", "type": "BOOK", "dist": 900, "can_approach": True}
    lord = {"i": 1, "name": "Sheogorath", "type": "NPC_", "dist": 9000, "can_approach": False,
            "shut_off": "by the Metal Gate, and no switch for it is known"}
    seen = {"survey_query": "Sheogorath", "last": {"action": "survey", "result": {"outcome": "searched"}},
            "survey": [book, lord]}
    keys = _keys(p._moves(seen, lambda a: a))
    assert not any(k.startswith(("found_", "plan_")) for k in keys)
    assert go.state == "done" and "shut off by the Metal Gate" in p.since_plan[-1]
    assert pilot.onward._found([book, lord], {"query": "Sheogorath"}) is None
    free = {**lord, "can_approach": True}
    del free["shut_off"]
    assert pilot.onward._found([book, free], {"query": "Sheogorath"}) == 1
    assert "found_1" in _keys(M.listed({**seen, "survey": [book, free]}))


def test_a_building_she_has_emptied_is_not_searched_again(flying, monkeypatch):
    s, p = flying(_Mind())
    search, body = pilot.Step({"type": "loot"}, ""), pilot.Step({"type": "loot", "ref": "FF002194"}, "")
    p.plan = pilot.Plan("On.", [search, body], journal=p._journal())
    monkeypatch.setattr(pilot.loot, "finished", lambda s: True)
    p._settle({"nearby": []})
    assert (search.state, body.state) == ("done", "open") and "searched this building" in p.since_plan[-1]


def test_a_short_wait_afterwards_is_not_how_the_walk_ended(flying):
    """An enemy came in the cave, "somebody may come" waited, and the walk to Erthor passed for failed."""
    s, p = flying(_Mind("plan_1"))
    p.plan = pilot.Plan("Get him.", [_travel("Erthor"), _travel("Adrienne")], journal=p._journal())
    p.consult({}, 1, "", nearby_refs=set())
    for action, end in (("survey", "searched"), ("travel", "hostile_near"), ("wait", "quiet")):
        p._hear({"last": {"action": action, "result": {"outcome": end}}})
    p._judge()
    step = p.plan.steps[0]
    assert (step.state, step.cut, step.tries) == ("open", 1, 0) and not p._wish


def test_a_door_used_back_and_forth_leaves_the_list(flying):
    s, p = flying(_Mind())
    key = "door_Door_0000CCCC"
    for n in range(pilot.DOORS + 1):
        rows = p._moves({"nearby": [DOOR]}, lambda a: a)
        assert (key in _keys(rows)) is (n < pilot.DOORS)
        p.lately.append((M.same({"type": "go_to", "ref": DOOR["ref"]}), "arrived"))


def test_two_doors_of_one_name_are_told_apart_by_the_way_she_is_on(flying):
    # AI-623
    s, p = flying(_Mind())
    doors = [{"ref": ref, "type": "DOOR", "name": "Door", "leads_to": "The Chaos Stronghold", "dist": 500}
             for ref in ("0000CCCC", "0000DDDD", "0000EEEE")]
    seen = {"nearby": doors, "floor_route": {"doors": [{"ref": "0000DDDD"}, {"ref": "0000EEEE"}]}}
    text = {row.action.get("ref"): row.text for row in p._moves(seen, lambda a: a)}
    assert text["0000CCCC"].endswith("not on her way")
    assert text["0000DDDD"].endswith("the next door on her way")
    assert text["0000EEEE"].endswith("on her way, later")


def test_a_door_inside_a_room_is_offered_once(flying):
    """rt_life_10 went from one to the other of two and back again, with nothing behind them (AI-600)."""
    s, p = flying(_Mind())
    inner = {**DOOR, "leads_to": None}
    assert "door_Door_0000CCCC" in _keys(p._moves({"nearby": [inner]}, lambda a: a))
    p.lately.append((M.same({"type": "go_to", "ref": DOOR["ref"]}), "arrived"))
    assert "door_Door_0000CCCC" not in _keys(p._moves({"nearby": [inner]}, lambda a: a))


def test_a_talk_with_nothing_new_is_not_offered_again():
    told = {"outcome": "done", "told_before": ["Rumors"]}
    assert pilot.ended("ask", told) in pilot.SETTLED
    assert pilot.ended("ask", {**told, "sold": {"Ruby": 1}}) == pilot.ended(
        "ask", {**told, "asked": [{"topic": "Bruma"}]}) == "done"


def _unsure(key, sure=0.25, **says):
    return minds.Choice(key, sure, {key: sure}, says, 100, 0.00001)


def test_who_can_only_wait_asks_for_a_plan(flying):
    """Urzara's plan began with a scroll that she could not use. Seven times she waited a second, with that
    plan in hand, and then the session was over."""
    _, p = flying(_Mind(), _Planner({"strategy": "Go on.", "steps": []}))
    p.plan = pilot.Plan("Dive.", [_travel("Fin Gleam", tries=1)], turn=1, journal=p._journal())
    wait = M.Move("wait", "Wait a second", {"type": "wait", "ms": 1000.0}, "here")
    assert not p._in_doubt({}, 5, wait, minds.Choice("wait", 1.0, {}, {}, 0, 0.0))
    assert p._wish == pilot.NO_MOVE and p._why_plan({}, 5) == pilot.NO_MOVE


def test_in_doubt_she_stays_until_the_plan_is_there(flying):
    """She walked in and out of a shop for five minutes, 20 to 35 percent sure each time (AI-533)."""
    gate, planner = threading.Event(), _Planner({"strategy": "Go in.", "steps": []})
    ask = planner.plan
    planner.plan = lambda *a: gate.wait(5) and ask(*a)
    key = "door_Door_0000CCCC"
    picks = [_unsure(key), _unsure(key), _unsure("open_Chest_0000DDDD"), _unsure(key)]
    s, p = flying(_Mind(*picks), planner)
    p.plan = pilot.Plan("Look round.", [_travel("Chapel", tries=1)], turn=1, journal=p._journal())
    chest = {"ref": "0000DDDD", "type": "CONT", "name": "Chest", "dist": 90.0}
    seen, refs = {"nearby": [DOOR, chest]}, {DOOR["ref"], chest["ref"]}
    p._patience = 0.05
    with pytest.raises(P.Overtaken):
        p.consult(seen, 5, "", nearby_refs=refs)
    assert p.planning is not None and p._doing is None and p._patience <= 0
    p._patience = 5.0
    threading.Timer(0.1, gate.set).start()
    turns, began = len(s.held), time.monotonic()
    with pytest.raises(P.Overtaken):
        p.consult(seen, 6, "", nearby_refs=refs)
    assert time.monotonic() - began < 3 and len(s.held) > turns  # one wait, in play, until the plan is there
    assert p.consult(seen, 7, "", nearby_refs=refs)[0]["action"]["type"] == "loot"  # on the spot
    p._patience = 0
    assert p.consult(seen, 8, "", nearby_refs=refs)[0]["action"]["type"] == "go_to"  # not for ever
    s, p = flying(_Mind(_unsure(key)), planner)  # nor does she walk off in the rest between two plans
    p.plan = pilot.Plan("Look round.", [_travel("Chapel", tries=1)], turn=1, journal=p._journal())
    p._plan_after = time.monotonic() + 0.1
    with pytest.raises(P.Overtaken):
        p.consult(seen, 5, "", nearby_refs=refs)
    assert p.planning is None
    s, p = flying(_Mind(_unsure(key)), planner)  # so soon after a plan there will be no other one
    p.plan = pilot.Plan("Look round.", [_travel("Chapel", tries=1)], turn=4, journal=p._journal())
    p._plan_after = time.monotonic() + 60
    assert p.consult(seen, 5, "", nearby_refs=refs)[0]["action"]["type"] == "go_to"


def test_a_step_that_is_used_up_does_not_hide_the_ones_behind_it(flying):
    """"Repair" came first and had been looked into. She stood at the gate of Skingrad with nothing of her
    plan on the list, Erthor beside her, and waited for a new one (AI-547)."""
    s, p = flying(_Mind())
    mend, brew = pilot.Step({"type": "repair"}, ""), pilot.Step({"type": "brew"}, "")
    p.plan = pilot.Plan("Report.", [mend, brew, _travel("Adrienne")], journal=p._journal())
    p.lately += [(M.same(mend.action), "no_eligible_gear"), *[(M.same(brew.action), "done")] * pilot.AGAIN]
    rows = p._moves({}, lambda a: a)
    assert rows[0].text.startswith("NEXT STEP") and rows[0].action["query"] == "Adrienne"
    assert (mend.state, brew.state) == ("done", "open")
    p._doing, p._ends = ("fight", "attack", None), ["killed"]
    p._judge()  # and after a fight there is something to mend again
    assert not p._used_up(M.same(mend.action))[0]


def test_a_walk_that_enemies_broke_off_three_times_is_still_the_next_step(flying):
    """rt_shara_53 left the tower for what was to come after its Sigil Stone (AI-711)."""
    s, p = flying(_Mind())
    stone, count = _travel("Sigil Stone"), _travel("Count Marius Caro")
    p.plan = pilot.Plan("Close the gate.", [stone, count], journal=p._journal())
    what = M.same(stone.action)
    p.lately += [(what, "hostile_near"), (what, "hp_drop"), (what, "hostile_near")]
    rows = [r for r in p._moves({}, lambda a: a) if r.source == "plan"]
    assert rows[0].text.startswith("NEXT STEP") and rows[0].action["query"] == "Sigil Stone"
    p.lately += [(what, "arrived")] * pilot.AGAIN  # she has been there three times
    assert next(r for r in p._moves({}, lambda a: a) if r.source == "plan").action["query"] == (
        "Count Marius Caro")


def test_a_step_that_asks_nobody_by_name_means_the_one_she_went_to(flying):
    ask = pilot.Step({"type": "ask"}, "Report.")
    s, p = flying(_Mind())
    p.plan = pilot.Plan("Report.", [_travel("Tertia Viducia", state="done"), ask], journal=p._journal())
    row = p._moves({"nearby": [SMITH]}, lambda a: a)[0]
    assert row.action == {"type": "ask", "ref": SMITH["ref"]} and "Tertia" in row.text
    assert p._stands_for[row.same] is ask
    assert p._moves({}, lambda a: a)[0].action == {"type": "travel", "query": "Tertia Viducia"}
    p.plan = pilot.Plan("Report.", [ask], journal=p._journal())
    assert "plan_1" in _keys(p._moves({"menu": {"kind": "dialogue"}}, lambda a: a))  # whoever she talks to
    by_name = pilot.Step({"type": "ask", "query": "tertia viducia"}, "")
    p.plan = pilot.Plan("Report.", [by_name], journal=p._journal())
    assert p._moves({"nearby": [SMITH]}, lambda a: a)[0].action == {"type": "ask", "ref": SMITH["ref"]}


def test_whom_she_asked_on_arrival_she_does_not_ask_again(flying):
    s, p = flying(_Mind("plan_1"))
    way, ask = _travel("Tertia Viducia"), pilot.Step({"type": "ask"}, "")
    p.plan = pilot.Plan("Report.", [way, ask, _travel("Chapel")], journal=p._journal())
    p.consult({}, 1, "", nearby_refs=set())
    for kind, result in (("survey", {"outcome": "searched"}), ("travel", {"outcome": "arrived"}),
                         ("ask", {"outcome": "done", "speaker": {"ref": SMITH["ref"]}, "asked": ["x"]})):
        p._hear({"last": {"action": kind, "result": result}})
    p._judge()
    assert (way.state, ask.state) == ("done", "done")
    p.plan = pilot.Plan("Report.", [_travel("Tertia Viducia"), pilot.Step({"type": "ask"}, "")],
                        journal=p._journal())
    p._settle({"nearby": [SMITH]})  # she stands before her
    assert p.plan.open[0].action == {"type": "ask"}


def test_a_lever_says_what_it_opens_and_a_shut_gate_is_no_place_to_go():
    """"Walk to Pull Lever, 91 m away" told Decision 2 nothing, and she walked past it (AI-546)."""
    lever = {"ref": "0003CE98", "type": "ACTI", "name": "Pull Lever", "dist": 213.0, "opens": "Rock Wall"}
    wall = {"ref": "0003CE4C", "type": "ACTI", "name": "Rock Wall", "dist": 300.0,
            "opened_by": "Pull Lever 0003CE98"}
    rows = M.listed({"nearby": [lever, wall]})
    assert [r.action for r in rows] == [{"type": "go_to", "ref": "0003CE98"}]
    assert "it opens the Rock Wall" in rows[0].text
    assert M.listed({"nearby": [{**lever, "used": True}]}) == []
    assert M.listed({"nearby": [{**lever, "beyond": "Drawbridge"}]}) == []
    assert M.listed({"nearby": [{"ref": "0003CE4C", "type": "ACTI", "name": "Rock Wall", "dist": 300.0,
                                 "stands_open": True}]}) == []


def test_a_button_is_not_pressed_again_while_its_gate_stands_open(flying, monkeypatch):
    """The second press shuts it: rt_life_01 shut the gate she had just walked through (AI-571)."""
    s, p = flying(_Mind())
    press = pilot.Step({"type": "go_to", "ref": "0003B9FB"}, "It opens the gate.")
    p.plan = pilot.Plan("On.", [press, _travel("Garrus")], journal=p._journal())
    monkeypatch.setattr(pilot.levers, "needless", lambda s, ref: False)
    p._settle({"nearby": []})
    assert press.state != "done"
    monkeypatch.setattr(pilot.levers, "needless", lambda s, ref: ref == "0003B9FB")
    p._settle({"nearby": []})
    assert press.state == "done" and "stands open" in p.since_plan[-1]
    # Nor is it offered because she happens to look at it, or at the gate itself.
    card = {"id": "activate_target", "summary": "Activate Push Button", "action": {"type": "activate"}}
    seen = {"situation": {"options": [card]}, "target": {"ref": "0003B9FB", "type": "ACTI"}}
    keys = [m.action for m in M.listed(seen)]
    assert {"type": "activate"} in keys
    for note in ({"opens": "Metal Gate", "used": True}, {"stands_open": True}, {"opened_by": "Push Button"}):
        shown = {**seen, "target": {**seen["target"], **note}}
        assert {"type": "activate"} not in [m.action for m in M.listed(shown)], note


def test_a_thing_right_before_her_is_used_and_not_walked_to():
    """AI-693: "Walk to Great Sigil Stone, 7 m away [done 1x lately, last: arrived]", with it at the
    crosshair."""
    stone = {"ref": "0003844F", "type": "ACTI", "name": "Great Sigil Stone", "dist": 151.0}
    at = {"ref": stone["ref"], "type": "ACTI", "name": stone["name"]}
    for more, action in (({}, {"type": "go_to", "ref": "0003844F"}), ({"target": at}, {"type": "activate"}),
                         ({"target": {**at, "crime_warning": True}}, {"type": "go_to", "ref": "0003844F"}),
                         ({"target": {"ref": "00000001"}}, {"type": "go_to", "ref": "0003844F"})):
        moves = [m for m in M.listed({"nearby": [stone], **more}) if m.key.startswith("use_")]
        assert [m.action for m in moves] == [action], more
    assert "right before her" in next(
        m.text for m in M.listed({"nearby": [stone], "target": at}) if m.key.startswith("use_"))


def test_the_picture_is_looked_at_beside_the_game(flying, monkeypatch):
    """With the picture in it, each choice took 0.74 seconds and not 0.15."""
    s, p = flying(mind := _Mind())
    monkeypatch.setattr(p, "_picture", lambda seen: b"jpeg")
    p.consult({"nearby": [DOOR]}, 1, "", nearby_refs={DOOR["ref"]})
    _until(p._looking.done.is_set)
    p.consult({"nearby": [DOOR]}, 2, "", nearby_refs={DOOR["ref"]})
    assert all("qa_missing_asset" not in asks for _, _, asks in mind.asked) and p._looking is None
    look = json.loads((p.out_dir / "looks.jsonl").read_text(encoding="utf-8"))
    assert look["turn"] == 1 and look["says"]["qa_missing_asset"] == 0.01


def test_the_planner_is_told_nothing_twice():
    """AI-750: 140 of 144 requests held the last result twice."""
    last = {"action": "travel", "frames": 121,
            "result": {"outcome": "arrived", "steps": 3, "legs": 6, "dist": 143}}
    past = [{"turn": 1, "action": {"type": "travel"}, "stop_reason": "arrived", "last": last}]
    ring, apron = {"name": "Ring", "on": True}, {"name": "Apron", "on": False}
    seen = {"last": last, "survey": [1], "readiness": {"score": 100, "bonus_gear": [ring, apron]}}
    assert pilot._worth_telling(seen, past) == {"readiness": {"score": 100, "bonus_gear": [apron]}}
    assert pilot._worth_telling({"last": last}, []) == {"last": last}  # said nowhere else
    assert "bonus_gear" in seen["readiness"] and len(seen["readiness"]["bonus_gear"]) == 2
    assert pilot._without_counts(past[0])["last"] == {
        "action": "travel", "result": {"outcome": "arrived", "dist": 143}}


def test_the_next_plan_is_made_during_the_last_step(flying):
    planner = _Planner({"strategy": "Report.", "steps": []})
    s, p = flying(_Mind("plan_2"), planner)
    left_over = pilot.Step({"type": "brew"}, "", tries=1)  # did not work here, and is still open
    p.plan = pilot.Plan("Go.", [left_over, _travel("Deetsan")], turn=1, journal=p._journal())
    p.consult({}, 4, "", nearby_refs=set())
    _until(lambda: p.planning.done.is_set())
    assert planner.asked == [pilot.LAST_STEP]


@pytest.mark.parametrize("steps, wanted", [
    ([_travel("Deetsan"), {"type": "survey", "query": "Kud-Ei"}], True),  # a look is over in no time
    ([_travel("Deetsan"), {"type": "heal"}], True),
    ([_travel("Deetsan"), {"type": "gather"}, {"type": "brew"}], True),  # often there is nothing (AI-724)
    ([_travel("Deetsan"), {"type": "ask", "topic": "Falcar"}], False),  # that may change everything
    ([{"type": "survey", "query": "Kud-Ei"}], False)])  # its answer is for the next plan
def test_a_plan_is_asked_for_while_the_last_long_step_goes_on(flying, steps, wanted):
    """AI-664: a plan that ended with a look left her standing for 10 to 16 seconds."""
    planner = _Planner({"strategy": "Report.", "steps": []})
    s, p = flying(_Mind("plan_1"), planner)
    steps = [x if isinstance(x, pilot.Step) else pilot.Step(x, "") for x in steps]
    p.plan = pilot.Plan("Go.", steps, turn=1, journal=p._journal())
    p.consult({}, 4, "", nearby_refs=set())
    if wanted:
        _until(lambda: p.planning.done.is_set())
    assert planner.asked == [pilot.LAST_STEP] * wanted


def test_a_plan_of_one_long_step_orders_the_next_at_once(flying):
    """It was too young for that, and the rest after it was not over: she stood for ten seconds behind it."""
    planner = _Planner({"strategy": "Report.", "steps": []})
    s, p = flying(_Mind("plan_1"), planner)
    p.plan = pilot.Plan("Go.", [_travel("Deetsan")], turn=4, journal=p._journal())
    p._plan_after = time.monotonic() + 60
    p.consult({}, 4, "", nearby_refs=set())
    _until(lambda: p.planning.done.is_set())
    assert planner.asked == [pilot.LAST_STEP]


@pytest.mark.parametrize("steps, does, wanted", [
    ([{"type": "ask", "query": "Deetsan"}], "ask", True),  # it asks whom she has walked to
    ([{"type": "ask", "query": "Deetsan"}], "travel", False),  # still on the way: the talk may change it all
    ([{"type": "ask", "query": "Deetsan"}], "activate", False),
    ([{"type": "ask", "query": "Deetsan"}, {"type": "sell"}], "ask", False),
    ([{"type": "ask", "query": "Deetsan"}, {"type": "survey", "query": "Kud-Ei"}], "ask", True)])
def test_what_goes_without_saying_orders_the_next_plan_too(flying, steps, does, wanted):
    """Mograsha talked for 31 seconds, stood there with nothing left to do, and only then was a plan made."""
    planner = _Planner({"strategy": "Report.", "steps": []})
    s, p = flying(_Mind("plan_1"), planner)
    way = _travel("Deetsan")
    p.plan = pilot.Plan("Go.", [way, *(pilot.Step(x, "") for x in steps)], turn=1, journal=p._journal())
    p._doing = "travel Deetsan", "travel", way
    p._goes_without_saying({"type": does}, {}, 5)
    if wanted:
        _until(lambda: p.planning.done.is_set())
        assert way not in p._last
    assert planner.asked == [pilot.LAST_STEP] * wanted
    p._goes_without_saying({"type": does}, {}, 6)
    assert len(planner.asked) == wanted  # once


class _Figures:
    def __init__(self):
        self.told = []

    def __getattr__(self, name):
        return lambda **figures: self.told.append((name, figures))


def test_the_figures_hear_of_each_decision_and_each_plan(flying):
    planner = _Planner({"strategy": "Report.", "steps": []})
    s, p = flying(_Mind("plan_1"), planner)
    s.decision_stats = figures = _Figures()
    p.plan = pilot.Plan("Go.", [_travel("Deetsan")], turn=1, journal=p._journal())
    reply, dec = p.consult({}, 4, "", nearby_refs=set())
    p._counted(4, reply, dec)
    p._count_end({"last": {"result": {"outcome": "arrived", "frames": 90}}}, 5)
    _until(lambda: p.planning.done.is_set())
    p._take_plan(5)
    told = dict(figures.told)
    assert [name for name, _ in figures.told] == [
        "on_planner_event", "on_decision", "on_decision_outcome", "on_planner_event"]
    assert told["on_decision"]["turn"] == 4 and told["on_decision"]["plan_open"] == 1
    assert told["on_decision"]["layer"] in ("plan", "decision")
    assert told["on_decision_outcome"] == {"turn": 4, "outcome": "arrived", "frames_run": 90}
    assert told["on_planner_event"]["event"] == "done" and told["on_planner_event"]["cost_usd"] == 0.01


def test_the_last_steps_stay_in_front_of_what_the_next_plan_says(flying):
    """AI-724: the next plan is there when she arrives, and she still gathers and brews."""
    planner = _Planner({"strategy": "Sell.", "steps": [
        {"action": {"type": "brew"}, "why": ""}, {"action": {"type": "sell"}, "why": ""}]})
    s, p = flying(_Mind("plan_1"), planner)
    way, look = _travel("Deetsan"), pilot.Step({"type": "survey", "query": "Kud-Ei"}, "")
    steps = [way, pilot.Step({"type": "gather"}, ""), pilot.Step({"type": "brew"}, ""), look]
    p.plan = pilot.Plan("Go.", steps, turn=1, journal=p._journal())
    p.consult({}, 4, "", nearby_refs=set())
    _until(lambda: p.planning.done.is_set())
    way.state = "done"
    p._take_plan(5)
    assert [x.action["type"] for x in p.plan.open] == ["gather", "brew", "sell"]


@pytest.mark.parametrize("wish, kept", [
    (pilot.LAST_STEP, False), (pilot.NOT_FIT, False), (pilot.NO_MOVE, False), (pilot.OFFER, True),
    (f"{pilot.FAILED}travel Deetsan (stuck)", False), (f"{pilot.FAILED}travel Vantus Prelius (stuck)", True)])
def test_what_was_wrong_with_the_old_plan_does_not_replace_the_new_one(flying, wish, kept):
    """AI-747: rt_life_51 began the old plan's last step while the new plan was being written. "Plan only what
    comes after" was then asked of the new one, and its way to Vantus Prelius was lost."""
    planner = _Planner({"strategy": "Tell them.", "steps": [
        {"action": {"type": "brew"}, "why": ""},
        {"action": {"type": "travel", "query": "Vantus Prelius"}, "why": ""}]})
    s, p = flying(_Mind("plan_1"), planner)
    p._wake_planner({}, 1)
    _until(lambda: p.planning.done.is_set())
    p._wish = wish
    p._take_plan(2)
    assert len(p.plan.open) == 2 and p._wish == (wish if kept else None)


@pytest.mark.parametrize("result, end", [
    ({"outcome": "done", "not_reached": [{"walk": "stuck"}], "took": {}}, "not_reached"),
    ({"outcome": "done", "took": {}, "searched": []}, "found_nothing"),
    ({"outcome": "done", "took": {"Gold": 3}}, "done"), ({"outcome": "stuck"}, "stuck")])
def test_a_search_that_never_got_there_is_not_done(result, end):
    assert pilot.ended("loot", result) == end


@pytest.mark.parametrize("wanted, offered", [("", True), ("sell at tertia's", True), ("rest", False)])
def test_people_who_told_all_are_left_alone_unless_the_plan_names_them(wanted, offered):
    rows = _keys(M.listed({"nearby": [SMITH]}, unasked=set(), wanted=wanted))
    assert ("ask_Tertia_Viducia_0000BBBB" in rows) is offered


def test_without_an_answer_she_does_the_first_move_and_it_is_no_decision(flying):
    s, p = flying(_Mind(minds.Choice(None, error="http 503")))
    reply, dec = p.consult({"nearby": [DOOR]}, 1, "", nearby_refs={DOOR["ref"]})
    assert reply["action"]["type"] == "travel" and dec["source"] == "fallback" and p.errors == 1


FOE = {"ref": "0x0000AAAA", "ft": 35, "pos": [0, 300, 0], "dist": 300.0, "hostile": 1, "dead": 0}


@pytest.mark.parametrize("now, why", [
    ({"hp": 97.0}, None), ({"hp": 80.0}, "she was hit"), ({"mode": 2}, "a menu opened or closed"),
    ({"nearby": [FOE]}, "an enemy appeared")])
def test_what_startles_her(now, why):
    before = {"mode": 1, "hp": 100.0, "possessions": {"max_hp": 100.0}, "pos": [0, 0, 0], "nearby": []}
    assert pilot.startled(before, {**before, **now}) == why


@pytest.mark.parametrize("dead, why", [(0, None), (1, "she was hit")])
def test_a_hit_in_a_fight_does_not_call_the_answer_off(dead, why):
    foe = {**FOE, "dead": dead}
    before = {"mode": 1, "hp": 100.0, "possessions": {"max_hp": 100.0}, "pos": [0, 0, 0], "nearby": [foe]}
    assert pilot.startled(before, {**before, "hp": 60.0}) == why


# --- how a session is set up ---

def _flow(**more):
    s = object.__new__(PlaySession)
    s.opt = PlayOptions(**{"decision_mode": "rt-play", "real_time": True, "senses": 3, **more})
    s.new_game, s._entered_world = True, True
    return s


def test_only_an_rt_play_session_in_real_time_flows():
    assert _flow().flows() and not _flow(real_time=False).flows()
    assert not _flow(decision_mode="situation-v1").flows()
    creating = _flow()
    creating._entered_world = False
    assert not creating.flows()


@pytest.mark.parametrize("menu, foe, fast", [
    (1008, [], True), (1, [], True), (1009, [], False), (1008, [FOE], False)])
def test_her_pack_and_a_shop_go_by_fast_but_not_a_talk_nor_with_an_enemy_near(menu, foe, fast):
    """70 of the 140 seconds she played were clicks in one shop (AI-531)."""
    s = _flow()
    s._in_skill, s.cur = True, {"mode": 2, "top_menu": menu, "pos": [0, 0, 0], "nearby": foe}
    assert s._in_pages() is fast


def test_the_web_page_never_has_the_goals_worked_out_for_itself(tmp_path, monkeypatch):
    """After every step, they were three quarters of the harness's work (AI-532), and with every decision
    they still held her up for 0.3 s, in a fight too (H-531)."""
    from vibqa.play import session as S

    s, made, lines = _flow(), [], []
    s.id, s.state, s.turns, s.attempt, s.seq, s.tokens, s.cost = "x", "playing", [], 0, 0, {}, None
    s.driver, s.goal, s.world, s.cur = SimpleNamespace(name="rt-play", model="m"), {}, None, {}
    s.t_start = s.model_calls = 0
    s.proc = s.verdict = s.breadcrumb = s.guidance = s._ctl_cmd = s._ck_parent = s._status_key = None
    s._t_ms, s._latest_frame = lambda: 0, lambda: None
    s._append = lambda name, row: lines.append(row["plan"])
    monkeypatch.setattr(S.preparation, "active", lambda goal: True)
    monkeypatch.setattr(S.tracker, "status", lambda *a: made.append(1) or {"goals": len(made)})
    for _ in range(4):
        s._status_at = 0.0
        s._status()
    assert len(made) == 1 and lines == [{"goals": 1}] * 4
    s.turns.append({"actor": "model"})
    s._status()
    s._running = False
    s._status(force=True)
    assert len(made) == 1
    s._goals_shown = {"goals": 7}  # what she saw last
    s._status(force=True)
    assert lines[-1] == {"goals": 7}


def test_a_route_to_a_floating_body_ends_at_the_path_below_it():
    """Vidkun rose to the surface of the well while she thought, and she swam at its wall (AI-534)."""

    grid = SimpleNamespace(z_tol=100.0, pts=[(0.0, 0.0, -430.0)], near=lambda x, y, r: [(0.0, 0)])
    s = SimpleNamespace(world=SimpleNamespace(water=lambda cell: 75.0))
    assert near.to_level(s, grid, {"cell_id": "1"}, [0.0, 0.0, -234.0]) == [0.0, 0.0, -430.0]
    assert near.to_level(s, grid, {"cell_id": "1"}, [0.0, 0.0, -367.0]) == [0.0, 0.0, -367.0]
    s.world.water = lambda cell: None  # no water: it is on another floor, and that is no straight way
    assert near.to_level(s, grid, {"cell_id": "1"}, [0.0, 0.0, -234.0]) == [0.0, 0.0, -234.0]


def test_it_counts_as_played_by_a_model_with_the_situation_model():
    opt = PlayOptions(goal="own_life", senses=3, decision_mode="rt-play")
    assert "rt-play" in PLAYED_BY_MODEL and P.situational(SimpleNamespace(opt=opt))
    assert driver_rules(opt) == minds.PLANNER


def test_the_start_command_makes_both_minds(tmp_path, monkeypatch):
    from vibqa.play import cli
    from vibqa.rt_play import providers

    monkeypatch.setattr(providers, "resolve_api_key", lambda cfg, name: "k")
    monkeypatch.setattr(providers, "provider_readiness", lambda cfg, name: {"ready": True, "reason": ""})
    import argparse
    parser = argparse.ArgumentParser()
    add_play_parser(parser.add_subparsers())
    args = parser.parse_args(["play", "start", "--build-id", "1", "--decision-mode", "rt-play",
                              "--planner-model", "claude-sonnet-5-6"])
    monkeypatch.setattr(minds, "ClaudeCliDriver", lambda *a, **k: SimpleNamespace(args=a, more=k))
    driver = cli._make_driver(SimpleNamespace(artifacts_root=tmp_path), args, tmp_path, "")
    assert driver.name == "rt-play" and driver.told() == {
        "decision_provider": "gemini-decision", "decision_model": "gemini-decision-2",
        "planner_provider": "claude-cli", "planner_model": "claude-sonnet-5-6"}


def _rt_args(**more):
    return SimpleNamespace(**{
        "build_id": 359, "goal": "own_life", "from_node": "shara_after_069_t05460", "seed_save": None,
        "vision": "every",
        "decision_provider": "gemini-decision", "decision_model": "", "decision_effort": "low", "label": "",
        "planner_provider": "claude-cli", "planner_model": "", "planner_effort": "low", "max_decisions": 0,
        "wall_limit_s": 600.0, "recoveries": 3,
        "keep_sandbox": False, "visible": False, "instances": 1, "session_id": "",
        **more})


def test_a_character_goal_starts_a_play_session_with_what_she_remembers(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(lives, "sessions_root", lambda cfg: tmp_path)
    monkeypatch.setattr(lives.career, "snapshot", lambda home, source: source)
    node = tmp_path / "_nodes" / "shara_after_069_t05460"
    node.mkdir(parents=True)
    (node / "node.json").write_text(json.dumps({"archetype": "An Orc knight"}), encoding="utf-8")
    home = career.folder(tmp_path, "shara_after")
    career.save(home, {**career.fresh("shara_after", "knight", 359), "losses": [{"at": "Kvatch"}]})
    (home / "fight_memory.json").write_text("{}", encoding="utf-8")
    began = []

    class Game:
        def __init__(self, argv, env, cwd):
            began.append((argv, env))

        def wait(self):
            return 0

    monkeypatch.setattr(lives.subprocess, "Popen", Game)
    cfg = SimpleNamespace(config_file=None, shim_dll=Path("shim.dll"),
                          play=SimpleNamespace(max_total_games=12))
    assert lives.start(cfg, _rt_args(), lambda prefix: f"{prefix}_x") == 0
    argv, env = began[0]
    assert argv[argv.index("--decision-mode") + 1] == "rt-play" and "--real-time" in argv
    assert "--archetype=An Orc knight" in argv and "--cross-build" in argv
    assert argv[argv.index("--limit-mode") + 1] == "wall" and "--max-turns" not in argv
    assert env["VIBQA_DUEL_ENGAGEMENT"] == "1" and env["VIBQA_HEADLESS"] == "1"
    assert (tmp_path / "_lives" / "shara_after" / "fight_memory.json").is_file()
    told = json.loads((tmp_path / "rt_x" / "career.json").read_text(encoding="utf-8"))
    assert told["losses"] == [{"at": "Kvatch"}] and not told["again"]
    assert lives.start(cfg, _rt_args(from_node="nobody"), None) == 1 and len(began) == 1
    new = _rt_args(goal="new_game", from_node="", alignment="chaotic_good")
    assert lives.start(cfg, new, lambda prefix: f"{prefix}_new") == 0  # a character that makes herself
    argv, _ = began[1]
    assert argv[argv.index("--goal") + 1] == "new_game" and "--from-node" not in argv
    assert "--alignment=chaotic_good" in argv and not any(a.startswith("--archetype") for a in argv)


def test_a_career_can_go_on_with_it(tmp_path):
    state = {**career.fresh("a", "knight", 7), "part": career.LIFE, "node": "a_001_t5",
             "player": {"--decision-mode": "rt-play", "--model": "m"}}
    knight = {"who": "Orc.", "parts": {"story": "Fight."}}
    argv = career.command(state, knight, "a_002", tmp_path / "c.json")
    assert argv[argv.index("--decision-mode") + 1] == "rt-play" and argv.count("--decision-mode") == 1
    assert argv[argv.index("--planner-model") + 1] == "m"
    new = career.command({**state, "part": "new_game"}, knight, "a_002", tmp_path / "c.json")
    assert new[new.index("--decision-mode") + 1] == "rt-play"  # from the title screen on (AI-758)


def test_the_note_about_too_much_weight_names_the_action():
    obs = {"possessions": {"carry_weight": 440, "carry_capacity": 350}}
    assert "Use drop without an option" in care.encumbrance(obs)["alert"]


# --- what is done already (AI-551) ---

def _ended(p, action, **result):
    p._hear({"last": {"action": action, "result": {"outcome": "done", **result}}})


def test_who_has_told_all_they_had_is_not_asked_again(flying):
    """rt_shara_07 asked Thaurron, and the plan that was being written meanwhile sent her back to them."""
    s, p = flying(_Mind())
    s.cur["game_hour"] = 23.5
    s.name_of = lambda ref, base: "Tertia Viducia"
    p._doing = ("ask", "ask", None)
    _ended(p, "ask", speaker={"ref": SMITH["ref"]}, asked=["x"])
    by_name, by_ref = {"type": "ask", "query": "Tertia Viducia"}, {"type": "ask", "ref": SMITH["ref"]}

    def after(action):
        p.plan = pilot.Plan("", [pilot.Step(action, ""), _travel("Garrus")], journal=p._journal())
        p._settle({"nearby": [SMITH]})
        return p.plan.steps[0].state

    assert after(by_name) == after(by_ref) == "done" and "told all they had" in p.since_plan[-1]
    s.cur["game_hour"] = 1.0
    assert after(by_ref) == "done"  # past midnight
    s.cur["game_hour"] = 9.0
    assert after(by_ref) == "open"  # the next morning they may have something new
    s.cur["game_hour"] = 1.0
    p._news = lambda: ("something happened",)
    assert after(by_ref) == "open"


@pytest.mark.parametrize("worst, hammers, cheap, near, state, first", [
    (100, 4, [], [], "done", {"type": "travel", "query": "Garrus"}),  # all is sound
    (100, 4, [(140, "Northwind")], [], "done", {"type": "travel", "query": "Garrus"}),  # no smith is here
    (100, 4, [(140, "Northwind")], [{"ref": SMITH["ref"], "name": "Varel"}], "open",
     {"type": "ask", "ref": SMITH["ref"]}),
    (60, 4, [], [], "open", {"type": "repair"}),
    (60, 0, [], [], "done", {"type": "travel", "query": "Garrus"}),
    (None, 4, [], [], "open", {"type": "repair"})])  # nothing is known about what she wears
def test_repair_is_a_step_only_while_something_can_be_mended(
        flying, monkeypatch, worst, hammers, cheap, near, state, first):
    monkeypatch.setattr(pilot.field_repair, "worst", lambda s: worst)
    monkeypatch.setattr(pilot.chores, "better_carried", lambda s: [])
    monkeypatch.setattr(pilot.chores, "blade_to_mend", lambda s: None)
    monkeypatch.setattr(pilot.preparation, "mending", lambda s, sound=70: (cheap, []))
    monkeypatch.setattr(pilot.market, "smiths", lambda s: near)
    s, p = flying(_Mind())
    s.cur["possessions"].update(items=[{"id": "0000000C", "count": hammers}], items_complete=True)
    step = pilot.Step({"type": "repair"}, "")
    p.plan = pilot.Plan("", [step, _travel("Garrus")], journal=p._journal())
    reply, _ = p.consult({"nearby": [SMITH]}, 1, "", nearby_refs={SMITH["ref"]})
    assert (step.state, reply["action"]) == (state, first)


TALK = {"menu": {"kind": "dialogue", "text": ["Varel Morvayn"], "options": [
    {"i": 0, "label": "Rumors"}, {"i": 1, "label": "Barter"}, {"i": 2, "label": "Repair"},
    {"i": 3, "label": "Goodbye"}]}}


def test_at_the_counter_the_plan_needs_no_question(flying, monkeypatch):
    monkeypatch.setattr(pilot.preparation, "mending", lambda s, sound=70: ([(140, "Northwind")], []))
    s, p = flying(mind := _Mind(), _Planner())
    repair = pilot.Step({"type": "repair"}, "")
    buy = pilot.Step({"type": "buy", "item": "Dwarven Greaves"}, "")
    p.plan = pilot.Plan("", [repair, buy], journal=p._journal())
    p._wake_planner = lambda seen, turn: None
    in_talk = {"n_options": 4, "nearby_refs": set()}
    monkeypatch.setattr(p, "_allowed", lambda *a: lambda action: None if action["type"] in (
        "repair", "buy") else action)  # neither goes before the counter is open
    assert p.consult(TALK, 1, "", **in_talk)[0]["action"] == {"type": "menu_select", "option": 2}
    _ended(p, "menu_select", repairs=[{"label": "Northwind", "gold": 140}])
    assert repair.state == "done"
    assert p.consult(TALK, 2, "", **in_talk)[0]["action"] == {"type": "menu_select", "option": 1}
    _ended(p, "menu_select")
    p._judge()
    assert buy.state == "open" and not mind.asked  # the counter is open, and nothing is bought yet
    p._doing = ("ask", "ask", None)  # and whatever buys it carries out the step
    _ended(p, "ask", bought={"Dwarven Greaves": 1})
    assert buy.state == "done"


def test_she_does_not_leave_the_shop_while_its_plan_is_written(flying):
    """She closed it while Sonnet wrote "buy the Dwarven Greaves", and went across the city to it again."""
    gate = threading.Event()
    s, p = flying(_Mind("pick_3", "pick_3"), planner := _Planner(
        {"strategy": "Buy.", "steps": [{"action": {"type": "ask"}, "why": "", }]}))
    plan = planner.plan
    planner.plan = lambda *a: (gate.wait(5), plan(*a))[1]
    s.cur["mode"] = 2
    p.plan = pilot.Plan("", [_travel("Garrus")], turn=1, journal=p._journal())
    p._doing = ("ask", "ask", None)
    _ended(p, "ask", better_than_yours=[{"item": "Dwarven Greaves", "price": 368}])
    threading.Timer(0.1, gate.set).start()
    with pytest.raises(P.Overtaken):
        p.consult(TALK, 1, "", nearby_refs=set(), n_options=4)
    assert planner.asked == [pilot.OFFER]
    p._take_plan(2)
    assert p.consult(TALK, 2, "", nearby_refs=set(), n_options=4)[0]["action"]["option"] == 3  # now she may


@pytest.mark.parametrize("door, says", [
    ({"lock_prompt": "Hard", "lock_note": "One try in 25."}, "Pick the lock of Wooden Door"),
    ({"lock_prompt": "Hard", "lock_note": "One try in 25.", "crime_warning": True}, None),  # burglary
    ({"lock_prompt": "Needs a key", "lock_note": "You carry its key (Guild Key): activate."}, "Activate"),
    ({}, "Activate")])
def test_a_locked_door_says_so_before_she_opens_the_lock(door, says):
    """She opened the lock of the same inn door twice, closed it, and came back (AI-559)."""
    card = {"id": "activate_target", "summary": "Activate Wooden Door", "action": {"type": "activate"}}
    seen = {"target": {"ref": "00047A11", "name": "Wooden Door", **door}, "situation": {"options": [card]}}
    text = {m.key: m.text for m in M.listed(seen)}.get("activate_target")
    assert text is None if says is None else text.startswith(says)


def test_a_locked_door_and_a_road_sign_are_no_places_to_go():
    rows = [{"ref": "0000000A", "type": "DOOR", "name": "Door", "dist": 90, **more}
            for more in ({}, {"ref": "0000000B", "locked": True})]
    sign = {"ref": "0000000C", "type": "ACTI", "name": "Road sign: Bruma", "signpost": True, "dist": 90}
    assert [m.action["ref"] for m in M.listed({"nearby": [*rows, sign]}) if "ref" in m.action] == ["0000000A"]


def test_who_only_greets_is_not_asked_again_before_the_journal_moves(flying):
    """Arielle says it all with her greeting, and was asked four times (AI-560)."""
    s, p = flying(_Mind())
    s.cur["game_hour"] = 14.0
    p._doing = ("ask:x", "ask", None)
    p._hear({"last": {"action": "ask", "result": {
        "outcome": "greeting_only", "speaker": {"ref": "0002FD6F", "name": None}}}})
    s.name_of = lambda ref, base: "Arielle Jurard"
    assert p._heard_out("0002FD6F") == "Arielle Jurard" and p._heard_out("0002DC05") is None


def test_the_news_of_a_talk_is_no_reason_for_a_second_one(flying, monkeypatch):
    """Rythe said he would paint a way out. The journal's new page was read a moment after the talk, and she
    spoke to him again while he painted, which broke that off for good (AI-598)."""
    s, p = flying(_Mind())
    s.cur["game_hour"], s.name_of = 9.6, lambda ref, base: "Rythe Lythandas"
    s.quest_updates = SimpleNamespace(pending={"a brush with death"}, moves=5)
    p._doing = ("ask:x", "ask", None)
    p._hear({"last": {"action": "ask", "result": {
        "outcome": "done", "speaker": {"ref": "0001BC27", "name": "Rythe Lythandas"}}}})
    s.quest_updates.pending = set()
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: {"A Brush with Death": "He beckoned me."})
    assert p._heard_out("0001BC27")
    rythe = {"ref": "0001BC27", "type": "NPC_", "name": "Rythe Lythandas", "dist": 105}
    assert not any(row.action["type"] == "ask" for row in p._moves({"nearby": [rythe]}, lambda a: a))
    s.quest_updates.moves = 6  # the way out is there
    assert not p._heard_out("0001BC27")
    assert any(row.action["type"] == "ask" for row in p._moves({"nearby": [rythe]}, lambda a: a))


def test_who_ended_a_quest_with_her_may_have_another(flying, monkeypatch):
    """Kud-Ei spoke only of the guild's errand as long as that ran. The amulet for the dream comes in the talk
    after it (AI-630)."""
    s, p = flying(_Mind())
    s.cur["game_hour"], s.name_of = 12.8, lambda ref, base: "Kud-Ei"
    quests = {"Bravil Recommendation": "I have the staff.", "Through A Nightmare, Darkly": "Kud-Ei waits."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: dict(quests))
    said = {"last": {"action": "ask", "result": {"outcome": "done", "speaker": {"ref": "0002F07F"}}}}
    for told in (False, True):
        p._before, p._doing = p._news(), ("ask:x", "ask", None)
        quests.pop("Bravil Recommendation", None)
        p._hear(said)
        assert bool(p._heard_out("0002F07F")) is told


@pytest.mark.parametrize("why, after, state", [
    ("Ask about Aid for Bruma.", _travel("Inn"), "done"),
    ("", pilot.Step({"type": "ask"}, ""), "done"),
    ("Mend the armor.", pilot.Step({"type": "repair"}, ""), "open"),
    ("Loot the chest.", _travel("Inn"), "open")])
def test_a_new_plan_does_not_send_her_to_the_one_she_has_just_asked(flying, why, after, state):
    s, p = flying(_Mind())
    s.cur["game_hour"], s.name_of = 13.0, lambda ref, base: "Count Andel Indarys"
    p._told["0001FB9E"] = p._news(), 12.5
    go = pilot.Step({"type": "travel", "query": "Andel Indarys"}, why)
    p.plan = pilot.Plan("Aid.", [go, after, _travel("Chorrol")], journal=p._journal())
    p._settle({"nearby": []})
    assert go.state == state


@pytest.mark.parametrize("hours, still", [
    (0.5, True), (2.9, True), (3.1, False), (25.1, False), (48.0, False)])
def test_a_day_later_somebody_has_something_new_to_say(flying, hours, still):
    """Sinderion had promised the elixir for the next day. 25 hours later he was asked in vain: by the hour of
    the day that was one hour (AI-885)."""
    s, p = flying(_Mind())
    s.cur["game_hour"], s._stash = 11.2, {"hours": 91.4}
    s.name_of = lambda ref, base: "Sinderion"
    p._told["0003E92C"] = p._news(), p._clock()
    s.cur["game_hour"], s._stash["hours"] = (11.2 + hours) % 24, 91.4 + hours
    assert bool(p._heard_out("0003E92C")) is still


def test_what_the_quest_will_bring_here_is_waited_for(flying):
    s, p = flying(_Mind())
    s.world = SimpleNamespace(same_space=lambda a, b: True)
    s.cur.update(cell_id="0001BB41", pos=[728, 3900, 395])
    p.plan = pilot.Plan("Out.", [go := _travel("Return Portal"), _travel("Inn")], journal=p._journal())
    row = {"i": 0, "name": "Return Portal", "type": "DOOR", "cell": "0001BB41", "pos": [773, 3714, 531],
           "there": "only once its quest has got that far"}
    seen = {"survey_query": "Return Portal", "survey": [row], "nearby": []}
    first = p._moves(seen, lambda a: a)[0]
    assert first.action == {"type": "listen"} and "not there yet" in first.text
    p._doing, p._ends = (first.same, "listen", p._stands_for[first.same]), ["quiet"]
    p._judge()
    assert (go.state, go.cut) == ("open", 1)
    there = {k: v for k, v in row.items() if k != "there"}
    assert p._moves({**seen, "survey": [there]}, lambda a: a)[0].action["type"] == "travel"
    s.cur["pos"] = [9000, 3900, 395]  # far away it is a place to go to, as any other
    assert p._moves(seen, lambda a: a)[0].action["type"] == "travel"


def test_the_planner_can_have_her_walk():
    step = {"type": "travel", "query": "Kvatch", "on_foot": True}
    action = minds.PLAN_SCHEMA["properties"]["steps"]["items"]["properties"]["action"]
    assert "on_foot" in action["properties"]
    assert pilot.said(step) == "travel Kvatch on foot"
    assert pilot.said({**step, "on_foot": False}) == "travel Kvatch"


def test_a_step_that_needs_a_thing_waits_until_she_carries_it(flying):
    """rt_life_23 had not found the stone that Martin wants, and rode to him without it (AI-657)."""
    s, p = flying(_Mind())
    s.goods_names = {"Great Welkynd Stone", "Welkynd Stone", "Lockpick"}
    s.name_of = lambda ref, base: {"0000000A": "Lockpick", "0000000B": "Great Welkynd Stone",
                                   "0000000C": "Welkynd Stone"}.get(base)
    book = s.cur["possessions"] = {"items_complete": True, "items": [{"id": "0000000C", "count": 1}]}
    bring = {"action": {"type": "travel", "query": "Martin"}, "needs": "the Great Welkynd Stone", "why": ""}
    step = pilot.read_plan({"strategy": "On.", "steps": [bring]})[0].steps[0]
    assert step.told()["needs"] == "the Great Welkynd Stone"
    # An ordinary Welkynd Stone is not the one.
    assert p._in_vain(step, {}) == "she does not carry it yet: the Great Welkynd Stone"
    book["items"].append({"id": "0000000B", "count": 1})
    assert p._in_vain(step, {}) is None
    book["items"].pop()
    for unknown in ("", "Martin's trust"):  # what is no thing keeps nobody from anything
        step.needs = unknown
        assert p._in_vain(step, {}) is None
    step.needs, book["items_complete"] = "Great Welkynd Stone", False
    assert p._in_vain(step, {}) is None


def test_nobody_lies_in_wait_for_a_meeting_of_a_later_stage(flying, monkeypatch):
    s, p = flying(_Mind())
    step, stage = pilot.Step({"type": "listen", "unseen": True}, ""), {0x1351B: 40}
    monkeypatch.setattr(pilot.quest_guide.quest_log, "stages_now", lambda session: stage)
    assert p._in_vain(step, {}) is None  # no quest under way that says so
    p.focus = SimpleNamespace(quest="The Lady of Paranoia")
    assert "Anya Herrick" in p._in_vain(step, {})
    stage[0x1351B] = 60
    assert p._in_vain(step, {}) is None


def test_only_quests_with_a_way_on_from_here_are_offered(flying, monkeypatch):
    """Those who can tell of The Antipodean Hammer live in the Shivering Isles (AI-657)."""
    s, p = flying(_Mind())
    searched = []
    ways = {"The Wayward Knight": [{"ref": "1", "no_way": "a shut gate"}], "Hunt": [{"ref": "2"}]}
    monkeypatch.setattr(pilot.quest_spots, "waiting", lambda s: [(x, None) for x in (*ways, "Hammer")])
    monkeypatch.setattr(pilot.quest_spots, "rows", lambda s, x, among=None: [] if among else (
        searched.append(x) or ways.get(x, [])))
    assert p._leads_on() == ["Hunt"] == p._leads_on() and len(searched) == 3  # looked for once in each place
    s.cur["cell_id"], ways["Hammer"] = "0000BEEF", [{"ref": "3"}]
    assert p._leads_on() == ["Hunt", "Hammer"]


def test_a_step_to_store_things_walks_there_first_and_ends_with_the_deposit(flying, monkeypatch):
    """rt_shara_15 stood in the tower with her chest, and the step was over with the arrival (AI-593)."""
    s, p = flying(_Mind())
    step = pilot.Step({"type": "stash"}, "Too much to carry.")
    p.plan = pilot.Plan("On.", [step], journal=p._journal())
    way = [{"type": "go_to", "ref": "00024B4C"}]
    monkeypatch.setattr(pilot.stash, "next_step", lambda session, obs, seen: way[0])
    assert p._meant(step, {}) == (way[0], "") and p._in_vain(step, {}) is None
    p._doing, p._ends = ("go_to 00024B4C", "go_to", step), ["arrived"]
    p._judge(6)
    assert step.state == "open" and step.cut == 1
    # The door to the tower was the last thing of the walk, and using one has no outcome of its own (AI-604).
    p._doing, p._ends = ("travel Tower", "travel", step), ["arrived", ""]
    p._judge(7)
    assert step.state == "open" and step.cut == 2
    way[0] = None
    monkeypatch.setattr(pilot.stash, "own", lambda session: {})
    assert p._in_vain(step, {}) == "she has no storage of her own"


def _shrine(root, monkeypatch, ends):
    """rt_life_09 in the Dagon Shrine: a save before Harrow, one without her gear, one just before the end."""
    monkeypatch.setattr(lives, "sessions_root", lambda cfg: root)
    monkeypatch.setattr(lives.career, "snapshot", lambda home, source: source)
    monkeypatch.setattr(lives.career, "last_state", lambda folder: {"cell_id": "0x000338EB"})
    monkeypatch.setattr(lives.career, "describe", lambda state, result, last, known: {
        "cell": "000338EB", "place": "Dagon Shrine", "foes": {"Mythic Dawn Acolyte": 3},
        "since": state["began"]})

    def save(nid, clock, parent="", keeper=None):
        folder = root / "_nodes" / nid
        folder.mkdir(parents=True, exist_ok=True)
        node = {"node_id": nid, "parent": parent, "cell_id": "0x1", "archetype": "Orc",
                "created_at": f"2026-12-26T00:{clock}+00:00",
                **({"stash": {"keeper": keeper}} if keeper else {})}
        (folder / "node.json").write_text(json.dumps(node), encoding="utf-8")
        (folder / "save.ess").write_bytes(b"")
        return node

    dream = {"name": "Henantier", "cell": "000704E3"}  # an old note, and no reason to go back further
    save("rt_life_08_t04056", "00:00")
    harrow = {"name": "Harrow", "cell": "00033912"}
    nodes = [save("rt_life_09_t04510", "18:00", "rt_life_08_t04056", dream),
             save("rt_life_09_t05026", "22:30", "rt_life_09_t04510", harrow),
             save("rt_life_09_t05035", "23:09", "rt_life_09_t05026", harrow)]
    began = []

    class Game:
        def __init__(self, argv, env, cwd):
            sid, start = argv[argv.index("--session-id") + 1], argv[argv.index("--from-node") + 1]
            began.append((sid, start, argv, env))
            (root / sid).mkdir(parents=True, exist_ok=True)
            (root / sid / "result.json").write_text(json.dumps({
                "session_id": sid, "stop_reason": ends[len(began) - 1], "from_node": start,
                "finished_at": "2026-12-26T00:23:50+00:00", "nodes": nodes if len(began) == 1 else []}),
                encoding="utf-8")

        def wait(self):
            return 1

    monkeypatch.setattr(lives.subprocess, "Popen", Game)
    cfg = SimpleNamespace(config_file=None, shim_dll=Path("shim.dll"), game_dir=root,
                          play=SimpleNamespace(max_total_games=12))
    return cfg, began


def test_after_a_death_she_goes_on_from_when_she_still_had_her_gear(tmp_path, monkeypatch, capsys):
    """rt_life_09 gave Harrow all she had and died at the altar in a robe. The session was over, and the next
    one knew nothing of it (AI-595)."""
    cfg, began = _shrine(tmp_path, monkeypatch, ["dead", "stopped"])
    args = _rt_args(from_node="rt_life_08_t04056", session_id="rt_life_09", wall_limit_s=3000.0,
                    label="Mazgra")
    assert lives.start(cfg, args, None) == 1
    assert [(sid, start) for sid, start, *_ in began] == [
        ("rt_life_09", "rt_life_08_t04056"), ("rt_life_10", "rt_life_09_t04510")]
    _, _, argv, env = began[1]
    assert "--label=Mazgra, on after a death" in argv
    assert Path(env["VIBQA_FIGHT_MEMORY"]) == tmp_path / "_lives" / "rt_life" / "fight_memory.json"
    told = json.loads(Path(argv[argv.index("--career") + 1]).read_text(encoding="utf-8"))
    assert told["again"] and told["losses"][-1]["keeper"]["name"] == "Harrow"
    assert "say no when you are asked for it" in career.told(told["losses"], None, 0)
    # The next start with this character still knows it.
    losses, _ = lives.past(tmp_path, "rt_life_10_t00100")
    assert losses[-1]["place"] == "Dagon Shrine"


@pytest.mark.parametrize("more, games", [
    ({"recoveries": 0}, 1), ({"recoveries": 1}, 2), ({}, 4), ({"wall_limit_s": 200.0}, 1)])
def test_she_goes_on_only_so_often_and_while_there_is_time(tmp_path, monkeypatch, more, games):
    cfg, began = _shrine(tmp_path, monkeypatch, ["dead"] * 4)
    lives.start(cfg, _rt_args(**{"from_node": "rt_life_08_t04056", "session_id": "rt_life_09",
                                 "wall_limit_s": 3000.0, **more}), None)
    assert len(began) == games


def test_a_number_that_is_taken_starts_nothing(tmp_path, monkeypatch, capsys):
    """rt_life_37 had already been played. Its end counted as the end of the new one, and rt_life_40
    went on from there (AI-692)."""
    cfg, began = _shrine(tmp_path, monkeypatch, ["dead"])
    (tmp_path / "rt_life_09").mkdir()
    (tmp_path / "rt_life_09" / "result.json").write_text("{}", encoding="utf-8")
    assert lives.start(cfg, _rt_args(from_node="rt_life_08_t04056", session_id="rt_life_09"), None) == 1
    assert not began and "rt_life_10" in capsys.readouterr().err


def test_whose_life_it_is_and_the_next_number(tmp_path):
    assert lives.name_of("rt_life_09", "x_01_t1") == "rt_life"
    assert lives.name_of("rt_20261226_001500_ab12cd", "rt_shara_14_t06083") == "rt_shara"
    (tmp_path / "rt_life_10").mkdir()
    assert lives.following(tmp_path, "rt_life_09") == "rt_life_11"
    assert lives.following(tmp_path, "rt_20261226_001500_ab12cd") == "rt_20261226_001500_ab12cd_2"


def test_another_character_does_not_inherit_a_life(tmp_path):
    args = _rt_args(from_node="rt_life_08_t04056")
    home, state = lives.life(tmp_path, "rt_life", args, "An Orc")
    state["losses"].append({"cell": "1"})
    career.save(home, state)
    assert lives.life(tmp_path, "rt_life", args, "An Orc")[1]["losses"] == [{"cell": "1"}]
    (tmp_path / "_nodes").mkdir(exist_ok=True)
    assert lives.life(tmp_path, "rt_life", _rt_args(from_node="new_01_t1"), "A Breton")[1]["losses"] == []


def test_a_clear_choice_does_not_wait_for_the_new_plan(flying):
    """rt_life_09 stood beside the Mysterium Xarxes, 82 percent for taking it, and stood by for a plan until
    five of the Mythic Dawn were upon her (AI-597). Doubt wakes only after DOUBTS=2 consecutive doubts."""
    key = "door_Door_0000CCCC"
    seen, refs = {"nearby": [DOOR]}, {DOOR["ref"]}
    s, p = flying(
        _Mind(_unsure(key, 0.82, new_plan=0.7), _unsure(key, 0.82, new_plan=0.7)),
        _Planner({"strategy": "Go in.", "steps": []}),
    )
    p.plan = pilot.Plan("Look round.", [_travel("Chapel", tries=1)], turn=1, journal=p._journal())
    assert p.consult(seen, 8, "", nearby_refs=refs)[0]["action"]["type"] == "go_to"
    assert p._wish is None  # 1st doubt is suppressed even without foes
    assert p.consult(seen, 9, "", nearby_refs=refs)[0]["action"]["type"] == "go_to"
    assert p._wish == "the decision model says the plan no longer fits"
    s, p = flying(
        _Mind(_unsure(key, 0.4, new_plan=0.7), _unsure(key, 0.4, new_plan=0.7)),
        _Planner({"strategy": "Go in.", "steps": []}),
    )
    p.plan = pilot.Plan("Look round.", [_travel("Chapel", tries=1)], turn=1, journal=p._journal())
    assert p.consult(seen, 8, "", nearby_refs=refs)[0]["action"]["type"] == "go_to"
    with pytest.raises(P.Overtaken):
        p.consult(seen, 9, "", nearby_refs=refs)


def test_in_a_fight_the_plan_has_to_be_doubted_twice(flying, monkeypatch):
    """AI-715: nine of 19 such plans of rt_shara_53 were asked for in a fight, and most only said whom to
    strike first, with the old steps behind it."""
    key = "door_Door_0000CCCC"
    seen, refs = {"nearby": [DOOR]}, {DOOR["ref"]}
    picks = [_unsure(key, 0.82, new_plan=n) for n in (0.7, 0.1, 0.7, 0.7)]
    s, p = flying(_Mind(*picks), _Planner({"strategy": "Go in.", "steps": []}))
    monkeypatch.setattr(p, "_foes", lambda: True)
    p.plan = pilot.Plan("Look round.", [_travel("Chapel", tries=1)], turn=1, journal=p._journal())
    wishes = []
    for turn in range(9, 13):
        p.consult(seen, turn, "", nearby_refs=refs)
        wishes.append(p._wish)
    assert wishes[:3] == [None] * 3 and "no longer fits" in wishes[3]


def test_she_does_not_take_the_map_to_the_town_she_is_in(flying):
    """rt_shara_16 stood at the guild's door in Leyawiin, with a plan from before the journey (AI-608)."""
    s, p = flying(_Mind())
    s.world = SimpleNamespace(region=lambda cell: "Leyawiin", in_town=lambda name: None)
    s.cur = {**s.cur, "cell_id": "0x0000613F"}
    first = pilot.Step({"type": "fast_travel", "query": "Leyawiin"}, "Dagail is there.")
    p.plan = pilot.Plan("On.", [first, pilot.Step({"type": "travel", "query": "Dagail"}, "Ask them."),
                                pilot.Step({"type": "travel", "query": "Leyawiin"}, "Again?"),
                                pilot.Step({"type": "fast_travel", "query": "Bravil"}, "Next town.")],
                        journal=p._journal())
    p.plan.steps[1].tries = 1
    offered = [m.action for m in p._moves({"nearby": [], "place": "Leyawiin"}, lambda a: a)
               if m.source == "plan"]
    assert first.state == "done"
    assert [a["query"] for a in offered] == ["Dagail", "Bravil"]


def test_a_locked_door_before_the_thing_is_no_arrival(flying):
    """She went on to report on the orders that lay behind it (AI-609)."""
    s, p = flying(_Mind())
    step = pilot.Step({"type": "travel", "query": "Jearl's Orders"}, "They are in the basement.")
    p.plan = pilot.Plan("On.", [step], journal=p._journal())
    s.cur = {**s.cur, "target": {"ref": "0x000303FA", "form_type": 24}, "hud": ["Average"]}
    p._doing, p._ends = ("travel Jearl's Orders", "travel", step), ["searched", "arrived"]
    p._judge(6)
    assert step.state == "open" and step.tries == 1 and "locked_door" in p._wish
    s.cur = {**s.cur, "hud": []}
    p._doing, p._ends = ("travel Jearl's Orders", "travel", step), ["searched", "arrived"]
    p._judge(7)
    assert step.state == "done"


def test_through_a_door_on_the_way_is_not_there_yet(flying):
    """"Travel to the Sigil Stone" was ticked off with half of the tower to go (AI-731)."""
    s, p = flying(_Mind())
    step = _travel("Sigil Stone")
    p.plan = pilot.Plan("On.", [step], journal=p._journal())
    for told, state in (({"not_there_yet": "Sigil Stone"}, "open"), ({}, "done")):
        s._onward_told = told
        p._doing, p._ends = ("travel Sigil Stone", "travel", step), ["searched", "arrived", ""]
        p._judge(6)
        assert step.state == state and step.cut == 1 and not step.tries


def test_what_rests_on_a_failed_step_waits_for_the_next_plan(flying):
    """rt_life_12 had not found the necromancers, and set out for the reward (AI-612)."""
    s, p = flying(_Mind())
    hunt, reward = _travel("Necromancer"), _travel("Shrine of Meridia")
    p.plan = pilot.Plan("Hunt.", [hunt, reward], journal=p._journal())
    moves = lambda: [m.key for m in p._moves({"nearby": []}, lambda a: a)]  # noqa: E731
    hunt.state = "failed"
    assert "plan_1" in moves()  # no plan is on its way
    p.planning = SimpleNamespace(done=SimpleNamespace(is_set=lambda: False))
    p.minds = SimpleNamespace(planner=object(), decision=p.minds.decision)
    assert "plan_1" not in moves() and "stand_by" in moves()
    assert p._obvious({}, p._moves({"nearby": []}, lambda a: a)).key == "stand_by"
    p._patience = 0
    assert "plan_1" in moves()  # she has waited long enough
    p._patience, hunt.action = 9.0, {"type": "loot"}
    assert "plan_1" in moves()  # the way to the shrine does not need it


@pytest.mark.parametrize("clicked, moves, told", [("Goodbye", 5, True), ("No.", 5, False), ("Yes.", 6, True)])
def test_a_talk_that_went_on_by_her_answers_counts_as_a_talk(flying, clicked, moves, told):
    """rt_shara_16 had promised Mazoga to fetch Weebam-Na, and the plan still wanted a talk with Mazoga. An
    answer that ended the talk with nothing gained is none (AI-613)."""
    s, p = flying(_Mind())
    s.cur["game_hour"], s.name_of = 10.1, lambda ref, base: "Mazoga the Orc"
    s.quest_updates = SimpleNamespace(pending=set(), moves=5)
    talk = pilot.Step({"type": "ask", "query": "Mazoga"}, "Accept.")
    p.plan = pilot.Plan("On.", [_travel("Mazoga"), talk, _travel("Weebam-Na")], journal=p._journal())
    p._hear({"last": {"action": "ask", "result": {
        "outcome": "choice", "speaker": {"ref": "0008596A", "name": "Mazoga the Orc"}}}, "menu": {}})
    p._hear({"last": {"action": "menu_select", "clicked_label": "The Count sent me.", "result": {}},
             "menu": {"kind": "dialogue"}})
    assert not p._heard_out("0008596A")
    s.quest_updates.moves = moves
    p._hear({"last": {"action": "menu_select", "clicked_label": clicked, "result": {}}})
    assert bool(p._heard_out("0008596A")) is told
    p._settle({"nearby": []})
    assert [x.action["query"] for x in p.plan.open][0] == ("Weebam-Na" if told else "Mazoga")


@pytest.mark.parametrize("who, spares", [("lawful good", True), ("chaotic evil", False)])
def test_a_friend_whom_her_blow_hit_is_no_target(flying, monkeypatch, who, spares):
    """rt_shara_16 killed Farwil Indarys, whom she had come to save (AI-614)."""
    s, p = flying(_Mind())
    monkeypatch.setattr(pilot.companions, "turned", lambda s, obs: [("00031BC6", 140.0)])
    monkeypatch.setattr(pilot.alignment, "of", lambda s: pilot.alignment.parse(who))
    p.plan = pilot.Plan("On.", [pilot.Step({"type": "attack", "ref": "00031BC6"}, "Farwil attacks.")],
                        journal=p._journal())
    rows = p._moves({"nearby": []}, lambda a: a)
    assert any(row.action["type"] == "attack" for row in rows) is not spares
    s.cur = {**s.cur, "mode": 1}
    out = pilot.onward._make_peace(s, {"mode": "game"}) if spares else None
    assert out is None or out["action"] == {"type": "yield", "ref": "00031BC6"}


def test_a_guide_that_was_read_at_an_older_stage_is_not_told_again(flying):
    """AI-636: at stage 45 the planner still read what to do at stage 35."""
    _, p = flying(_Mind())
    at = ["stage 35"]
    p._journal = lambda: at[0]
    p.looked_up = [{"topic": "guide", "query": "Lease", "answer": "Sleep there"},
                       {"topic": "map", "query": "Anvil", "answer": "west"}]
    p._read_at = ["stage 35", None]
    assert len(p._still_true()) == 2
    at[0] = "stage 45"
    assert [row["topic"] for row in p._still_true()] == ["map"]


def test_what_was_read_of_her_pack_is_read_again_when_that_has_changed(flying):
    """AI-741: rt_shara_59 had bought the Glow Dust, still read that she had none, and went for another."""
    s, p = flying(_Mind())
    asked = []

    def skill(action):
        asked.append(action["topic"])
        return lambda: {"steps": 0, "rows": [i["id"] for i in s.cur["possessions"]["items"]]}

    s._skill_for = skill
    s.cur = {**s.cur, "possessions": {"items": []}}
    p._look_up([{"topic": "inventory", "query": "Glow Dust"}, {"topic": "completed"}])
    assert [row["answer"] for row in p._still_true()] == ['{"rows":[]}'] * 2 and len(asked) == 2
    s.cur = {**s.cur, "possessions": {"items": [{"id": "0001EBE8", "count": 1}]}}
    for _ in range(2):
        assert [row["answer"] for row in p._still_true()] == ['{"rows":["0001EBE8"]}', '{"rows":[]}']
    assert asked == ["inventory", "completed", "inventory"]  # once for each change


@pytest.mark.parametrize("took, waits", [(6.0, 12.0), (12.0, 16.8), (40.0, 20.0)])
def test_she_waits_for_a_plan_as_long_as_this_planner_takes(flying, took, waits):
    s, p = flying(_Mind("stand_by"), _Planner())
    p._asked = (1, "there is no plan yet", ())
    p.planning = SimpleNamespace(done=threading.Event(), error=None, result=Decision(
        reply={"strategy": "Rest.", "steps": []}, latency_s=took))
    p.planning.done.set()
    p._take_plan(1)
    assert p._patience == pytest.approx(waits)


def _teacher(s, knows=()):
    s.world = SimpleNamespace(sells_again=lambda ref, hour: None, providers={
        SMITH["ref"]: {"offers": ["Spell merchant"], "spells": [{"name": "Protect"}]}})
    s.magic = SimpleNamespace(describe=lambda fid: {"name": "Protect"})
    s.cur["possessions"] = {"spells": [{"id": "0000A002"}] if knows else []}


def test_a_spell_is_bought_in_the_talk_and_under_its_own_button(flying):
    """"Buy Protect" led to "Barter", or to a talk that ended in goodbye (AI-777)."""
    s, p = flying(_Mind())
    _teacher(s)
    menu = {"kind": "dialogue", "options": [{"i": 3, "label": "Barter"}, {"i": 4, "label": "Buy spells"}]}
    action = {"type": "buy", "item": "Protect"}
    spell = pilot.market.the_spell(s, "protect")
    assert spell == "Protect" and pilot._counter(action, menu, lambda a: None, spell)["i"] == 4
    assert pilot._counter({**action, "item": "Yarn"}, menu, lambda a: None, None)["i"] == 3
    buy = pilot.Step(action, "")
    p.plan = pilot.Plan("Buy.", [buy], journal=p._journal())
    assert p._in_vain(buy, {}) is None
    _teacher(s, knows=True)
    assert p._settle({}) is None and buy.state == "done"


def test_a_thing_bought_under_another_spelling_is_bought(flying):
    s, p = flying(_Mind())
    s.goods_names = {"Repair Hammer"}
    buy = pilot.Step({"type": "buy", "item": "repair hammers", "count": 2}, "")
    p.plan = pilot.Plan("Buy.", [buy], journal=p._journal())
    p._on_the_way({"bought": {"Repair Hammer": 2}, "errand": {"Repair Hammer": "bought 2"}})
    assert buy.state == "done"


def test_a_door_is_used_up_by_itself_and_not_by_the_ones_before_it(flying):
    # Three ladders of the Emma May, and the way off the ship was gone from the list, with Gable behind her
    # and the door under the crosshair (AI-780).
    s, p = flying(_Mind())
    way_out = {"ref": "00036692", "type": "DOOR", "name": "Broken Hull", "leads_to": "Blackwood"}
    seen = {"nearby": [way_out], "target": way_out, "situation": {"options": [
        {"id": "activate_target", "summary": "Go through Broken Hull", "action": {"type": "activate"}},
        {"id": "engage_guarded", "summary": "Fight", "action": {
            "type": "attack", "ref": "000366BB", "style": "guarded"}}]}}

    def offered():
        return {m.key for m in p._moves(seen, lambda action: action)}

    for ladder in ("00036694", "0004BE3A", "00036693", "0004BE3A"):
        p.lately.append((p._what(pilot.M.Move("", "", {"type": "activate"}, "situation"),
                                 {"target": {"ref": ladder}}), "cell_changed"))
    assert "activate_target" in offered()
    for _ in range(pilot.AGAIN):
        p.lately.append((p._what(pilot.M.Move("", "", {"type": "activate"}, "situation"), seen), "opened"))
    assert "activate_target" not in offered()


def _dive(s, air=20.0):
    s.cur = {**s.cur, "body": {"underwater": 1, "breath": air, "breath_max": 33.7}}


def test_under_water_she_comes_up_for_air_instead_of_standing_by(flying):
    s, p = flying(_Mind(), _Planner())
    assert p._idle().key == "stand_by"
    _dive(s)
    assert p._idle().action == {"type": "surface"}
    assert pilot.UP in {m.key for m in p._moves({"nearby": [DOOR]}, lambda action: action)}
    s.cur["possessions"] = {"max_hp": 100.0, "effects": [{"code": "WABR", "active": 1}]}
    assert p._idle().key == "stand_by"  # she can breathe
    s.cur["possessions"] = {"max_hp": 100.0}
    p.lately.extend([(pilot.M.same({"type": "surface"}), "ceiling")] * pilot.TRIES)
    assert p._idle().key == "stand_by"  # there is no way up


def test_no_thought_goes_on_while_her_air_runs_out(flying):
    # batch1_knight_015 had 10.6 seconds of air, waited 10.9 for a plan, and drowned (AI-779).
    gate = threading.Event()
    s, p = flying(_Mind(wait=gate))
    s.on_think = lambda: _dive(s, 7.9)
    with pytest.raises(P.Overtaken, match="air"):
        p.consult({"nearby": [DOOR]}, 1, "", nearby_refs={DOOR["ref"]})
    gate.set()


def _titled(name="Night Falls on Sentinel", kind="BOOK", **more):
    return {"i": 0, "name": name, "type": kind, "static": True, "doors": 1, "cell": "0003131C",
            "leads_to": "Goblin Jim's Cave", "via": "Wood Door to Goblin Jim's Cave", "dist": 178444, **more}


@pytest.mark.parametrize("query, hit, only", [
    ("The Sentinel", _titled(), True), ("Night Falls on Sentinel", _titled(), False),
    ("The Sentinel", _titled("The Sentinel", "CELL"), False),
    ("Brush", _titled("Brush of Truepaint", "MISC"), False),
    ("Sentinel", _titled(via=None), False)])
def test_a_landmark_is_not_the_book_with_its_name_in_the_title(flying, query, hit, only):
    """batch1_knight_039 crossed the country for that book, and died on the way (AI-812)."""
    s, p = flying(_Mind())
    go = _travel(query)
    p.plan = pilot.Plan("On.", [go, _travel("Nexus")], journal=p._journal())
    seen = {"survey_query": query, "survey": [hit],
            "last": {"action": "survey", "result": {"outcome": "searched"}}}
    assert ("found_0" in _keys(p._moves(seen, lambda a: a))) != only == (go.state == "done")
    assert not only or "full title" in p.since_plan[-1]
    p.plan = None  # looked up without a plan: it is offered, as what it is
    text = next(r.text for r in p._moves(seen, lambda a: a) if r.key == "found_0")
    assert ("only its title has" in text) == only


def test_who_an_enemy_kept_her_from_is_left_until_it_is_gone(flying, monkeypatch):
    """batch1_neutral_044 ran to the same two people ten times, with a troll behind her (AI-810)."""
    s, p = flying(_Mind())
    rythe, nexus = _travel("Rythe Lythandas"), _travel("Nexus")
    p._hear({"last": {"action": "ask", "result": {"outcome": "hostile_near", "whom": "Rythe Lythandas"}}})
    monkeypatch.setattr(p, "_foes", lambda: True)
    monkeypatch.setattr(s, "name_of", lambda ref, base: "Rythe Lythandas", raising=False)
    assert "enemy this near" in p._in_vain(pilot.Step({"type": "ask", "ref": "0001BC27"}, ""), {})
    assert "enemy this near" in p._in_vain(rythe, {}) and p._in_vain(nexus, {}) is None
    monkeypatch.setattr(p, "_foes", lambda: False)
    assert p._in_vain(rythe, {}) is None


def test_the_step_behind_a_used_up_one_is_checked_too(flying, monkeypatch):
    """batch1_neutral_048 went to hand over a letter that she did not have (AI-822)."""
    s, p = flying(_Mind())
    fetch, bring, on = _travel("Corruption and Conscience"), _travel("Garrus Darelliun"), _travel("Nexus")
    p.plan = pilot.Plan("Get it, bring it.", [fetch, bring, on], journal=p._journal())
    monkeypatch.setattr(p, "_in_vain", lambda x, seen: "she does not carry it yet" if x is bring else None)
    monkeypatch.setattr(p, "_used_up", lambda what, *a, **k: ("Corruption" in what, []))
    texts = [r.text for r in p._moves({}, lambda a: a) if r.key.startswith("plan_")]
    assert len(texts) == 1 and "Nexus" in texts[0]


@pytest.mark.parametrize("tries", [0, 1])  # the obvious next step, and one that the decision model picks
def test_she_does_not_leave_town_while_the_plan_is_rewritten(flying, monkeypatch, tries):
    """The jailor of Bruma went to open the gate, and batch1_knight_055 set out for Chorrol (AI-835)."""
    s, p = flying(_Mind(*["plan_1"] * 6), _Planner())
    monkeypatch.setattr(p, "_allowed", lambda *a: lambda action: action)
    trip = pilot.Step({"type": "fast_travel", "query": "Chorrol"}, "If he refuses.", tries=tries)
    done = threading.Event()

    def writing(why):
        p.plan = pilot.Plan("Ask the jailor.", [trip], turn=1, journal=p._journal())
        p.planning, p._asked, p._patience = SimpleNamespace(done=done), (1, why, p._journal()), 0.05

    writing("the journal has moved on")
    with pytest.raises(P.Overtaken):
        p.consult({}, 2, "", nearby_refs=set())
    assert p._doing is None and p._patience <= 0
    assert p.consult({}, 3, "", nearby_refs=set())[0]["action"]["type"] == "fast_travel"  # not for ever
    writing(pilot.LAST_STEP)  # ordered because she sets out: this trip is what comes before it
    assert p.consult({}, 4, "", nearby_refs=set())[0]["action"]["type"] == "fast_travel"
    writing("the journal has moved on")
    monkeypatch.setattr(p, "_foes", lambda: True)
    assert p.consult({}, 5, "", nearby_refs=set())[0]["action"]["type"] == "fast_travel"  # away from here


def _pack(n, dist=300):
    return [{"ref": f"000000A{i}", "type": "CREA", "name": "Xivilai", "hostile": True, "dist": dist + i,
             "health_pct": 100} for i in range(n)]


def test_with_a_pack_on_her_she_runs_back_out_and_takes_no_small_steps(flying, monkeypatch):
    """batch1_good_085 stepped back from one enemy after the other until she was dead (AI-871)."""
    s, p = flying(_Mind())
    door = {"ref": "0005D1EB", "type": "DOOR", "dist": 2000}
    monkeypatch.setattr(pilot.skills, "_find", lambda obs, ref: door if ref == door["ref"] else None)
    monkeypatch.setattr(pilot.skills, "refuge", lambda session, ref: True)
    s.name_of, s.came_by = lambda ref, base: "Door to Chapel Undercroft", "0005D1EB"

    def kinds(n, dist=300):
        rows = p._moves({"nearby": _pack(n, dist)}, lambda a: a)
        assert any(r.action["type"] == "attack" for r in rows)
        return {r.action["type"] for r in rows}, [r.action for r in rows if r.key == "way_back"]

    run = {"type": "go_to", "ref": "0005D1EB", "past_enemies": True}
    few, none = kinds(2)
    assert "retreat" in few and not none
    assert "retreat" in kinds(3, dist=900)[0]
    many, back = kinds(3)
    assert "retreat" not in many and back == [run]
    pack = _pack(3)
    for dist, said in ((300, True), (900, False)):  # one of them came along before (AI-873)
        pack[0].update(followed_her=True, dist=dist)
        row, = [r for r in M.no_escape([pilot.M.Move("way_back", "Run", run, "here")], {"nearby": pack})]
        assert ("Xivilai followed you" in row.text) is said and row.action == run
    others = [M.Move("engage_guarded", "Fight", {"type": "attack"}, "situation")]
    assert M.no_escape(others, {"nearby": [{**pack[0], "dist": 100}]}) == others
    s.keyed_doors = {"0005D1EB"}  # locked behind her: no way out
    assert kinds(3)[1] == []
    del s.keyed_doors
    monkeypatch.setattr(pilot.heels, "no_run", lambda session: True)
    assert kinds(3)[1] == []
    s.came_by = None
    assert kinds(3)[1] == []


def test_an_option_says_who_beat_her_there():
    """AI-879: the search knew it, and the list the planner chooses from did not say it."""
    danger = "Goblin Warlords beat you here before."
    rows = [{"i": 0, "name": "Lady's Mantle", "danger": danger}, {"i": 1, "name": "Lady's Mantle"}]
    first, second = M.listed({"survey_query": "Lady's Mantle", "survey": rows})
    assert f"[DANGER: {danger}]" in first.text and "DANGER" not in second.text
    door, = [m for m in M.listed({"nearby": [{**DOOR, "danger": danger}]}) if m.action["type"] == "go_to"]
    assert danger in door.text


def test_a_step_to_trade_with_the_dead_fails_and_one_to_their_body_does_not(flying, monkeypatch):
    s, p = flying(_Mind())
    monkeypatch.setattr(pilot.whereabouts, "all_dead", lambda session, name: name == "Rasheda")

    def step(kind, **more):
        return pilot.Step({"type": kind, **more}, "")

    p.plan = pilot.Plan("Sell.", [_travel("Rasheda"), step("sell"), step("ask", query="Rasheda"),
                                  _travel("Rasheda"), step("loot"), _travel("Varnado"), step("sell")],
                        journal=p._journal())
    assert [p._dead(x) for x in p.plan.steps] == ["Rasheda", None, "Rasheda", None, None, None, None]
    p._settle({})
    assert p.plan.steps[0].state == "failed" and "Rasheda is dead" in p._wish


def test_a_quest_that_stays_silent_is_not_offered_and_does_not_bind_her(flying, monkeypatch):
    s, p = flying(_Mind())
    title, quiet = "The Wayward Knight", [None]
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: {title: "Come to the chamber."})
    monkeypatch.setattr(pilot.quest_spots, "silent", lambda s, name: quiet[0] if name == title else None)
    p.focus, step = pilot.focus.Focus(title, "Come to the chamber."), _travel(title)
    assert p._leads_on() == [title] and p._on_quest() and p._in_vain(step, {}) is None
    quiet[0] = "nothing came of it"
    assert p._leads_on() == [] and not p._on_quest() and p._in_vain(step, {}) == "nothing came of it"
    assert p._in_vain(_travel("Bruma"), {}) is None


@pytest.mark.parametrize("cur, over, why", [
    ({}, "you died", "game over"), ({"mode": 2, "menu": 1001}, None, pilot.MENU)])
def test_nothing_is_thought_out_over_her_body_or_behind_a_box(flying, cur, over, why):
    """"Martin has been slain" stood on the screen, and the answer about the fight was waited for."""
    gate = threading.Event()
    s, p = flying(_Mind(wait=gate))
    p._overtaken = pilot.OVERTAKEN  # however often she was startled before
    s._game_over = lambda: over if s.held else None

    def end():
        s.cur = {**s.cur, **cur}

    s.on_think = end
    with pytest.raises(P.Overtaken, match=why):
        p.consult({"nearby": [DOOR]}, 1, "", nearby_refs={DOOR["ref"]})
    assert len(s.held) == 1
    gate.set()


def _before(tmp_path, *rows):
    folder = tmp_path / "ai_1" / "situation"
    folder.mkdir(parents=True)
    (folder / pilot.STATE).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf8")


def test_after_a_death_she_goes_on_with_the_plan_of_the_save(flying, tmp_path):
    """She stood for eleven seconds after each load, until the planner had said again what she knew."""
    def row(t, *steps):
        return {"t": t, "strategy": "Fetch the ring.", "steps": [
            {"action": {"type": kind, "query": what}, "state": state} for kind, what, state in steps]}

    _before(tmp_path, row(10, ("travel", "Borba", "open")),
            row(40, ("travel", "Borba", "done"), ("travel", "Jensine", "open")),
            row(60, ("travel", "the way out", "open")))
    gate = threading.Event()
    s, p = flying(_Mind("plan_1"), _Planner({"strategy": "Rest.", "steps": []}))
    s.dir = tmp_path / "ai_2"
    s.dir.mkdir()
    s.opt.from_node = "ai_1_t00050"
    seen = {"nearby": [DOOR], "lost_before": "You died here to a Troll."}
    reply, _ = p.consult(seen, 0, "", nearby_refs={DOOR["ref"]})
    assert reply["action"] == {"type": "travel", "query": "Jensine"}
    assert p.plan.strategy == "You died here to a Troll. Fetch the ring." and len(p.plan.steps) == 1
    _until(lambda: s.driver.planner.asked)  # beside the game
    assert "earlier save" in s.driver.planner.asked[0]
    gate.set()


@pytest.mark.parametrize("rows, node", [
    ([], "ai_1_t00050"), ([{"t": 60}], "ai_1_t00050"), ([{"t": 1}], None),
    ([{"t": 1, "kind": "attack"}], "ai_1_t00050")])
def test_no_plan_is_taken_up_that_was_not_there_or_begins_with_a_fight(flying, tmp_path, rows, node):
    _before(tmp_path, *({"t": r["t"], "strategy": "x", "steps": [
        {"action": {"type": r.get("kind", "travel"), "query": "Borba"}, "state": "open"}]} for r in rows))
    s, p = flying(_Mind())
    s.dir, s.opt.from_node = tmp_path / "ai_2", node
    p._go_on({}, 0)
    assert p.plan is None and p._began


def test_how_the_plan_stands_is_kept_once_for_each_change(flying):
    s, p = flying(_Mind("plan_1", "plan_1", "plan_1"))
    p.plan = pilot.Plan("Shop.", [_travel("Borba"), _travel("Jensine")], journal=p._journal())
    p._keep_state()
    p._keep_state()
    p.plan.steps[0].state, s.turn_index = "done", 7
    p._keep_state()
    text = (s.dir / "situation" / pilot.STATE).read_text(encoding="utf8")
    rows = [json.loads(x) for x in text.splitlines()]
    assert [(r["t"], [x["state"] for x in r["steps"]]) for r in rows] == [
        (0, ["open", "open"]), (7, ["done", "open"])]


def test_one_plan_does_not_give_up_a_quest_for_a_fault_of_the_game(flying, monkeypatch):
    log, gave_up = {"The Ring": "Find it."}, []
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: dict(log))
    monkeypatch.setattr(pilot.quest_spots, "broken", lambda s, quest: gave_up.append(quest))
    s, p = flying(_Mind())
    p._ops_db_path = lambda: None
    p.focus = pilot.focus.Focus("The Ring", "Find it.")
    issue = {"kind": "engine_bug", "summary": "The ring cannot be reached."}

    def blame(turn):
        p._record_planner_issue(issue, turn=turn, seen={})
        return bool(gave_up)

    assert not blame(10) and not blame(11)  # the same plan, or the next one right after it
    log["The Ring"] = "Bring it back."
    assert not blame(30)  # the quest has moved on since
    assert blame(30 + pilot.FRESH)


def test_engine_bug_prefers_ref_quest_and_dedupes_across_cells(flying, monkeypatch, tmp_path):
    """AI-1063: issue['ref'] matching an open quest overrides umbrella focus.quest and emits a
    cell-independent dedupe_key that OpsStore deduplicates against legacy promoted cell-scoped rows."""
    import sqlite3

    from vibqa.ops.store import OpsStore

    log = {
        "Understanding Madness": "Do both.",
        "The Lady of Paranoia": "Wait in the chamber.",
        "Unstuck Quest": "Check the shrine.",
    }
    gave_up = []
    db_path = tmp_path / "ops.sqlite"
    store = OpsStore(db_path)
    legacy = store.record_raw_incident(
        source="planner",
        kind="engine_bug",
        summary="Legacy promoted Paranoia bug.",
        dedupe_key="planner:engine_bug:00012F54:The Lady of Paranoia",
    )
    store.mark_incident(legacy["id"], status="promoted", promoted_issue_id="G-214")

    monkeypatch.setattr(pilot.quest_log, "current", lambda s: dict(log))
    monkeypatch.setattr(pilot.quest_spots, "broken", lambda s, quest: gave_up.append(quest))
    monkeypatch.setattr(
        pilot.quest_spots,
        "open_stages",
        lambda s: [(0x5, "The Lady of Paranoia", 130), (0x6, "Unstuck Quest", 20)],
    )
    notified = []
    monkeypatch.setattr(pilot, "notify_play_incident", lambda *a, **kw: notified.append((a, kw)))
    s, p = flying(_Mind())
    p._ops_db_path = lambda: db_path
    p.focus = pilot.focus.Focus("Understanding Madness", "Do both.")
    issue = {"kind": "engine_bug", "ref": "the lady of paranoia", "summary": "Scene stalled."}

    p._record_planner_issue(issue, turn=10, seen={"cell": "0004FE19"})
    p._record_planner_issue(issue, turn=10 + pilot.FRESH, seen={"cell": "000158C4"})

    assert gave_up == ["The Lady of Paranoia"]
    assert notified == []

    # A new quest engine_bug from two different cells shares one cell-independent dedupe_key.
    other = {"kind": "engine_bug", "ref": "Unstuck Quest", "summary": "Shrine unresponsive."}
    p._record_planner_issue(other, turn=20, seen={"cell": "00001111"})
    p._record_planner_issue(other, turn=21, seen={"cell": "00002222"})

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = [
        dict(r)
        for r in conn.execute("SELECT id, dedupe_key, hit_count, status FROM raw_incidents ORDER BY id")
    ]
    conn.close()
    assert len(rows) == 2
    assert rows[0]["id"] == legacy["id"] and rows[0]["hit_count"] == 3 and rows[0]["status"] == "promoted"
    assert rows[1]["dedupe_key"] == "planner:engine_bug:quest:20:Unstuck Quest"
    assert rows[1]["hit_count"] == 2


@pytest.mark.parametrize("until, known, kept", [
    (pilot.Until.LATER, False, True), (pilot.Until.SUPPLIED, False, True), (pilot.Until.KEY, True, True),
    (pilot.Until.KEY, False, False), (None, False, False)])
def test_a_quest_that_only_waits_is_not_given_up(flying, monkeypatch, until, known, kept):
    """Two tries at a shop that was shut for the night, and the next plan went elsewhere."""
    log = {"The Ring": "See Borba.", "Another": "Go north."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: dict(log))
    monkeypatch.setattr(pilot.quest_spots, "silent", lambda s, quest: False)
    monkeypatch.setattr(pilot.quest_news, "stuck", lambda s, quest: False)
    monkeypatch.setattr(pilot.skills, "locked_target", lambda obs: DOOR["ref"])
    monkeypatch.setattr(pilot.skills, "lock_hint", lambda s, obs, ref: {} if not known else {
        "key": "Borba's Key"})
    monkeypatch.setattr(pilot.vision, "shop_shut", lambda s, ref: False)
    s, p = flying(_Mind())
    step = _travel("Borba")
    p.plan, p.focus = pilot.Plan("x", [step]), pilot.focus.Focus("The Ring", "See Borba.")
    step.state = "failed"
    step.until = p._only_waits(SimpleNamespace(until=until))
    assert bool(step.until) is kept and p._on_quest() is kept
    kept_on = kept and p.focus.strays("Another", log)
    p.focus.turned_down = None
    other = {"strategy": "Go north.", "quest": "Another", "steps": []}
    assert p._strays(other, pilot.FAILED + "travel Borba") is kept_on is kept
    assert ("only waits" in (p._wish or "")) is kept


def test_an_attack_can_name_somebody_and_needs_a_reason(flying, monkeypatch):
    """"attack Rufio" had no reference, and struck at the air."""
    s, p = flying(_Mind())
    rufio = {"ref": "000000B1", "type": "NPC_", "name": "Rufio", "dist": 90.0}
    monkeypatch.setattr(pilot.talk, "people", lambda s: [{"ref": "000000B1", "name": "Rufio"}])
    why = {}
    monkeypatch.setattr(pilot.alignment, "may_attack_person", lambda s, ref: why.get(ref))
    s.name_of = lambda ref, base: "Rufio"
    step = pilot.Step({"type": "attack", "query": "Rufio", "style": "tactical"}, "The contract.")
    p.plan = pilot.Plan("x", [step], journal=p._journal())
    seen = {"nearby": [rufio]}
    assert p._meant(step, seen)[0] == {"type": "attack", "ref": "000000B1", "style": "tactical"}
    assert not p._may_strike("000000B1", seen) and p._in_vain(step, seen)
    why["000000B1"] = '"A Contract" is about them'
    assert p._may_strike("000000B1", seen) and not p._in_vain(step, seen)
