"""Comprehensive unit tests for AI-1099 Team 1: Expedition commitment, stale-premise take-over check,
aside skip, step-level `leaves` guard, bounded `surrender`, scoped doubt, `moves._chores` & `errands`
protection, strict schema invariants, and `plan_state.jsonl` v2 lineage restore.
"""

from __future__ import annotations

import json
import threading
from types import SimpleNamespace

import pytest

from tests import test_rt_play_life as life
from vibqa.play import codex_driver, errands
from vibqa.play.results import ActionResult, Until
from vibqa.play.situation_v1.context import PREPARATION_PROMPT
from vibqa.rt_play import commitment, focus, minds, pilot
from vibqa.rt_play import moves as M

flying = life.flying
_REAL_ERRANDS_TAKE = errands.take

ALLIES = "Allies for Bruma"
PARANOIA = "Paranoia"
WHODUNIT = "Whodunit?"
ALLIES_ENTRY = "Close the Oblivion Gate outside Chorrol to earn Chorrol's aid."


def _plan_reply(quest: str | None, *actions: dict, goal: str | None = None, leaves: dict | None = None,
                errand: str | None = None) -> dict:
    out: dict = {
        "strategy": "Advance the objective.",
        "steps": [{"action": a, "why": "next"} for a in actions],
    }
    if quest is not None:
        out["quest"] = quest
    if goal is not None:
        out["goal"] = goal
    if leaves is not None:
        out["leaves"] = leaves
    if errand is not None:
        out["errand"] = errand
    return out


def _run_planner_cycle(
    p: pilot.RtPilot, turn: int, seen: dict | None = None, wish: str | None = None
) -> None:
    if wish is not None:
        p._wish = wish
    p._plan_after = 0.0
    p._wake_planner(seen or {}, turn)
    assert p.planning is not None and p.planning.done.wait(3)
    p._poll_planner()
    p._take_plan(turn, seen or {})


# --- 1. Expedition keying & ledger round-trip ---

def test_expedition_keying_distinguishes_chorrol_vs_anvil_gates_and_roundtrips_ledger():
    chorrol = commitment.Expedition(
        quest=ALLIES,
        entry=ALLIES_ENTRY,
        kind="oblivion",
        root_cell="0x00014e8b",
        origin_cell="0x00009777",
        region_cells=["00014E8B", "000340A1"],
        milestone="Reach Tsunami upper bridge",
        started_turn=240,
        started_hour=14.5,
    )
    anvil = commitment.Expedition(
        quest=ALLIES,
        entry="Close the Oblivion Gate outside Anvil.",
        kind="oblivion",
        root_cell="0x00027442",
        origin_cell="0x00008321",
    )
    assert chorrol.id == "allies_for_bruma:00014E8B"
    assert anvil.id == "allies_for_bruma:00027442"
    assert chorrol.id != anvil.id
    assert chorrol.note_cell("0x000475f0") is True
    assert chorrol.note_cell("000475F0") is False
    assert "deaths_at_level" not in chorrol.to_dict()

    sess = SimpleNamespace(_stash={})
    commitment.store_session_expedition(sess, chorrol)
    raw_json = json.dumps(sess._stash)
    loaded_sess = SimpleNamespace(_stash=json.loads(raw_json))
    restored = commitment.session_expedition(loaded_sess)
    assert restored is not None
    assert restored.id == chorrol.id
    assert restored.region_cells == ["00014E8B", "000340A1", "000475F0"]
    legacy = commitment.Expedition.from_dict({**chorrol.to_dict(), "deaths_at_level": {"9": 1}})
    assert legacy is not None and legacy.id == chorrol.id

    commitment.store_session_expedition(loaded_sess, None)
    assert "expedition" not in loaded_sess._stash


# --- 2. plan_state.jsonl v2 lineage restore (torn suffix, foreign sibling, death count, dropped attack) ---

def _write_node(root, nid: str, session_id: str, turn: int, parent: str = "") -> None:
    d = root / "_nodes" / nid
    d.mkdir(parents=True, exist_ok=True)
    (d / "node.json").write_text(
        json.dumps({"node_id": nid, "session_id": session_id, "turn": turn, "parent": parent}),
        encoding="utf-8",
    )


def test_plan_state_v2_lineage_fencing_ignores_torn_suffix_future_turns_and_siblings(tmp_path):
    exp_chorrol = commitment.Expedition(
        quest=ALLIES, entry=ALLIES_ENTRY, kind="oblivion", root_cell="00014E8B"
    )
    exp_sibling = commitment.Expedition(
        quest=PARANOIA, entry="Watch Bernadette.", kind="city_interior", root_cell="00099999"
    )
    s1_dir = tmp_path / "s1" / "situation"
    s1_dir.mkdir(parents=True)
    row_30 = {
        "t": 30,
        **commitment.build_plan_state_row(
            strategy="Climb Tsunami.",
            goal="quests",
            who="An Orc knight.",
            steps=[{"action": {"type": "travel", "query": "Sigil Stone"}, "why": "close", "state": "open"}],
            focus_state={"quest": ALLIES, "entry": ALLIES_ENTRY},
            expedition=exp_chorrol,
            plan_quest=ALLIES,
            plan_turn=4,
            last_event="acquire",
        ),
    }
    row_80_future = {
        **row_30,
        "t": 80,
        "strategy": "Future branch after save cut.",
    }
    row_unknown_ver = {
        **row_30,
        "t": 35,
        "schema_version": 99,
        "strategy": "Unsupported future schema.",
    }
    with (s1_dir / "plan_state.jsonl").open("w", encoding="utf-8") as fh:
        fh.write(json.dumps(row_30) + "\n")
        fh.write(json.dumps(row_unknown_ver) + "\n")
        fh.write(json.dumps(row_80_future) + "\n")
        fh.write('{"t": 45, "strategy": "torn_json_line_at_eof')  # torn suffix without newline/quote

    # Foreign sibling session that happened to write at t=40 must never be read!
    sib_dir = tmp_path / "s_sibling" / "situation"
    sib_dir.mkdir(parents=True)
    (sib_dir / "plan_state.jsonl").write_text(
        json.dumps({
            "t": 40,
            **commitment.build_plan_state_row(
                strategy="Sibling plan.",
                goal="quests",
                who="Thief.",
                steps=[],
                expedition=exp_sibling,
            ),
        }) + "\n",
        encoding="utf-8",
    )

    # Child session s2 died at t=12 before writing plan_state.jsonl; its parent node is s1_t00050
    (tmp_path / "s2" / "situation").mkdir(parents=True)
    _write_node(tmp_path, "s1_t00050", "s1", 50, parent="seed:start")
    _write_node(tmp_path, "s2_t00012", "s2", 12, parent="s1_t00050")

    snap = commitment.read_lineage_plan_state(tmp_path, "s2_t00012", chunk_bytes=128)
    assert snap is not None
    assert snap["t"] == 30
    assert snap["strategy"] == "Climb Tsunami."
    assert snap["expedition"]["id"] == "allies_for_bruma:00014E8B"


def test_lineage_restore_preserves_expedition_and_increments_deaths_even_when_attack_step_dropped(
    flying, tmp_path, monkeypatch
):
    journal_map = {ALLIES: ALLIES_ENTRY}
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: journal_map)
    exp = commitment.Expedition(
        quest=ALLIES, entry=ALLIES_ENTRY, kind="oblivion", root_cell="00014E8B"
    )
    s1_dir = tmp_path / "ai_1" / "situation"
    s1_dir.mkdir(parents=True)
    saved_row = {
        "t": 42,
        **commitment.build_plan_state_row(
            strategy="Fight Dremora on Corpse Masher.",
            goal="quests",
            who="An Orc knight.",
            steps=[
                {"action": {"type": "attack", "ref": "FF001122", "style": "tactical"},
                 "why": "clear lift", "state": "open"}
            ],
            focus_state={"quest": ALLIES, "entry": ALLIES_ENTRY},
            expedition=exp,
            plan_quest=ALLIES,
            plan_turn=10,
            last_event="acquire",
        ),
    }
    (s1_dir / pilot.STATE).write_text(json.dumps(saved_row) + "\n", encoding="utf-8")

    s, p = flying(life._Mind())
    s._stash = {"containers": {}}
    s.saved_stats = {"level": 7}
    s.opt.career = {
        "losses": [{"cell": "00014E8B", "place": "Chorrol Gate", "level": 7, "reason": "dead"}]
    }
    s.dir = tmp_path / "ai_2"
    s.dir.mkdir()
    s.opt.from_node = "ai_1_t00050"
    p._go_on({"lost_before": "You died here to a Dremora."}, 0)

    # Leading attack step is dropped (`p.plan is None`), yet expedition + focus are restored
    # and career losses remain visible via `commitment.deaths_at`.
    assert p.plan is None
    assert p.focus is not None and p.focus.quest == ALLIES
    assert p.expedition is not None and p.expedition.id == "allies_for_bruma:00014E8B"
    assert len(commitment.deaths_at(s, cells=p.expedition.region_cells, level=7)) == 1


# --- 3. Side jobs (`aside`) never fail a quest plan or wake PlannerMind ---

def test_aside_failure_in_expedition_skips_cleanly_without_waking_planner_or_dropping_quest(
    flying, monkeypatch
):
    journal_map = {ALLIES: ALLIES_ENTRY}
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: journal_map)
    planner = life._Planner(_plan_reply(ALLIES, {"type": "travel", "query": "Sigil Stone"}))
    s, p = flying(life._Mind("plan_1"), planner)
    s._stash = {"containers": {}}
    p.focus = focus.Focus(ALLIES, ALLIES_ENTRY)
    p.expedition = commitment.Expedition(
        quest=ALLIES, entry=ALLIES_ENTRY, kind="oblivion", root_cell="00014E8B"
    )
    repair_step = pilot.Step({"type": "repair"}, "mend armor")
    loot_step = pilot.Step({"type": "loot"}, "check sack")
    stone_step = pilot.Step({"type": "travel", "query": "Sigil Stone"}, "close gate")
    p.plan = pilot.Plan("Climb tower.", [repair_step, loot_step, stone_step], turn=2, journal=p._journal())

    # Simulate t=241 Fume Vaults failed repair (`hammer_unavailable`) -> skipped aside!
    p._doing = (M.same(repair_step.action), "repair", repair_step)
    p._ends = [ActionResult.from_legacy("repair", {"outcome": "hammer_unavailable"})]
    p._judge(3)
    assert repair_step.state == "done"
    assert any("skipped aside" in line for line in p.since_plan)
    assert p._wish is None
    assert p._on_quest() is True

    # Simulate failed optional loot (`not_reached`) -> skipped aside!
    p._doing = (M.same(loot_step.action), "loot", loot_step)
    p._ends = [ActionResult.from_legacy("loot", {"outcome": "not_reached"})]
    p._judge(4)
    assert loot_step.state == "done"
    assert p._wish is None
    assert p._on_quest() is True
    assert p.plan.open == [stone_step]

    p._wake_planner({}, 4)
    assert p.planning is None and not planner.asked

    # When a later step `needs` the item, a failed buy/loot is NOT skipped as an aside!
    key_loot = pilot.Step({"type": "loot", "ref": "000999AA"}, "take key")
    unlock_step = pilot.Step({"type": "go_to", "ref": "000475F4"}, "upper door", needs="Sigil Key")
    p.plan = pilot.Plan("Get key.", [key_loot, unlock_step], turn=5, journal=p._journal())
    assert p._is_aside_step(key_loot) is False


# --- 4. Take-over stale-premise check (`_take_plan`) on `in_transit` and Z-shift ---

@pytest.mark.parametrize("mode", ["lifts_in_transit", "kinematic_z_shift"])
def test_take_plan_drops_stale_failure_recovery_when_lift_rides_up(flying, monkeypatch, mode):
    """vanilla_new_knight_031 t=273..274: z=-528.5 at ask time -> +188.4 at take-over drops Plan #29."""
    journal_map = {ALLIES: ALLIES_ENTRY}
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: journal_map)
    events: list[dict] = []
    plan_29 = _plan_reply(
        None,
        {"type": "fast_travel", "query": "Chorrol"},
        goal="practice_weapon",
        errand="Fetch practice dagger from Chorrol stash.",
    )
    monkeypatch.setattr(errands, "take", _REAL_ERRANDS_TAKE)
    s, p = flying(life._Mind(), life._Planner(plan_29))
    monkeypatch.setattr(errands, "take", _REAL_ERRANDS_TAKE)
    s._stash = {"containers": {}}
    s.decision_stats = SimpleNamespace(
        on_planner_event=lambda **kw: None,
        on_commitment_change=lambda **kw: events.append(kw),
    )
    s.cur.update(cell_id="000340A1", pos=[100.0, 200.0, -528.5])
    p.focus = focus.Focus(ALLIES, ALLIES_ENTRY)
    p.expedition = commitment.Expedition(
        quest=ALLIES, entry=ALLIES_ENTRY, kind="oblivion", root_cell="00014E8B",
        region_cells=["00014E8B", "000340A1"],
    )
    commitment.store_session_expedition(s, p.expedition)
    errands.take(s, "Allies for Bruma: ascend Tsunami and take the Sigil Stone.")

    upper_door = pilot.Step(
        {"type": "go_to", "ref": "000475F4"}, "cross upper bridge", state="failed", tries=2
    )
    keep_step = pilot.Step({"type": "travel", "query": "Sigil Stone"}, "take stone")
    p.plan = pilot.Plan("Ride Corpse Masher up.", [upper_door, keep_step], turn=1, journal=p._journal())
    p._wish = f"{pilot.FAILED}go to 000475F4 (lift_away)"

    p._wake_planner({}, 273)
    assert p.planning is not None and p.planning.done.wait(3)
    assert p._asked_z == pytest.approx(-528.5) and p._asked_step_idx == 0

    # Meanwhile during THINK / checkpoint, Corpse Masher carries her up!
    if mode == "lifts_in_transit":
        monkeypatch.setattr(
            pilot.lifts,
            "in_transit",
            lambda session, obs=None: {"lift": "0006C0DA", "dir": "up", "z": -120.0},
            raising=False,
        )
    else:
        monkeypatch.setattr(pilot.lifts, "in_transit", lambda session, obs=None: None, raising=False)
        monkeypatch.setattr(
            pilot.lifts,
            "here",
            lambda session: [SimpleNamespace(ref="0006C0DA")],
            raising=False,
        )
        s.cur["pos"] = [100.0, 200.0, 188.4]

    p._poll_planner()
    p._take_plan(274, {})

    # Plan #29 was DROPPED, old step reopened, expedition & errand untouched!
    assert p.plan.strategy == "Ride Corpse Masher up."
    assert upper_door.state == "open" and upper_door.tries == 0
    assert (errands.view(s) or {})["errand"].startswith("Allies for Bruma")
    assert any(e["event"] == "stale_premise_dropped" for e in events)
    assert any("dropped stale recovery plan" in line for line in p.since_plan)


# --- 5. Plan #29 / #30 / #31 / #32 step-level departure rejection ---

@pytest.mark.parametrize(
    "bad_plan, expected_tag",
    [
        # Plan #29: omitted quest + practice_weapon
        (_plan_reply(None, {"type": "go_to", "ref": "00014E8B"}, goal="practice_weapon"), "quest_omitted"),
        # Plan #30 / #31: quest explicitly "Allies for Bruma", yet goal=practice_weapon + fast_travel Chorrol
        (_plan_reply(ALLIES, {"type": "fast_travel", "query": "Chorrol"}, goal="practice_weapon"),
         "town_goal:practice_weapon"),
        # Plan #31 variant: quest="Allies for Bruma", goal="quests", fast_travel Chorrol
        (_plan_reply(ALLIES, {"type": "fast_travel", "query": "Chorrol"}, goal="quests"),
         "fast_travel:Chorrol"),
        # Town stash while in Oblivion gate
        (_plan_reply(ALLIES, {"type": "stash"}, goal="quests"), "town_stash"),
        # Plan #32: quest="Allies for Bruma", travel to unrelated city Anvil
        (_plan_reply(ALLIES, {"type": "travel", "query": "Anvil"}, goal="quests"),
         "travel_city_from_oblivion:Anvil"),
    ],
)
def test_step_leaves_expedition_catches_plans_29_30_31_32_and_pilot_rejects_them(
    flying, monkeypatch, bad_plan, expected_tag
):
    journal_map = {ALLIES: ALLIES_ENTRY, PARANOIA: "Meet Glarthir."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: journal_map)
    exp = commitment.Expedition(
        quest=ALLIES, entry=ALLIES_ENTRY, kind="oblivion", root_cell="00014E8B",
        region_cells=["00014E8B", "000340A1"],
    )
    leaves, tag = commitment.step_leaves_expedition(bad_plan, exp, journal=journal_map)
    assert leaves is True and tag == expected_tag

    events: list[dict] = []
    s, p = flying(life._Mind(), life._Planner(bad_plan))
    s._stash = {"containers": {}}
    s.decision_stats = SimpleNamespace(
        on_planner_event=lambda **kw: None,
        on_commitment_change=lambda **kw: events.append(kw),
    )
    p.focus = focus.Focus(ALLIES, ALLIES_ENTRY)
    p.expedition = exp
    commitment.store_session_expedition(s, exp)
    monkeypatch.setattr(
        p,
        "_open_ways",
        lambda cells, target=None: {
            "untried": ["Tsunami Upper Door 000475F4"],
            "way_left": "35m",
            "way_back_later": "420m",
        },
    )
    orig_step = pilot.Step({"type": "travel", "query": "Sigil Stone"}, "close gate")
    p.plan = pilot.Plan("Stay in gate.", [orig_step], turn=1, journal=p._journal())

    # Even when triggered by FAILED (`lift_away`), active expedition blocks unverified exit!
    _run_planner_cycle(p, 10, wish=f"{pilot.FAILED}go to 000475F4 (lift_away)")
    assert p.plan.strategy == "Stay in gate."
    assert p.expedition is not None and p.expedition.id == "allies_for_bruma:00014E8B"
    assert "not tried: Tsunami Upper Door 000475F4" in (p._wish or "")
    assert "way_left: 35m" in (p._wish or "")
    assert any(e["event"] == "reject_leave" for e in events)
    # Check `about["expedition"]` passed to PlannerMind had pure route facts and no magic score
    told_exp = s.driver.planner.told[-1]["expedition"]
    assert told_exp["untried_ways"] == ["Tsunami Upper Door 000475F4"]
    assert told_exp["way_left"] == "35m" and "score" not in told_exp


def test_city_interior_expedition_blocks_street_exit_and_other_city_travel():
    exp = commitment.Expedition(
        quest=WHODUNIT,
        entry="Eliminate the guests inside Summitmist Manor.",
        kind="city_interior",
        root_cell="000123AA",
        origin_cell="skingrad",
    )
    ok_inside = _plan_reply(WHODUNIT, {"type": "ask", "query": "Primo Antonius"}, goal="quests")
    assert commitment.step_leaves_expedition(ok_inside, exp) == (False, "")

    bad_exit = _plan_reply(WHODUNIT, {"type": "travel", "query": "Door to Skingrad"}, goal="quests")
    assert commitment.step_leaves_expedition(bad_exit, exp)[0] is True

    bad_city = _plan_reply(WHODUNIT, {"type": "travel", "query": "Anvil"}, goal="quests")
    assert commitment.step_leaves_expedition(bad_city, exp) == (True, "travel_other_city:Anvil")


# --- 6. Mechanical `verify_leave` predicates & bounded `surrender` escape hatch ---

def test_verify_leave_all_six_reasons_positive_and_negative():
    exp = commitment.Expedition(
        quest=ALLIES, entry=ALLIES_ENTRY, kind="oblivion", root_cell="00014E8B"
    )
    j_same = {ALLIES: ALLIES_ENTRY}
    j_moved = {ALLIES: "I closed the Chorrol Oblivion Gate."}

    # 1. journal
    assert not commitment.verify_leave({"reason": "journal", "about": "done"}, exp, journal=j_same)[0]
    assert commitment.verify_leave({"reason": "journal", "about": "done"}, exp, journal=j_moved)[0]

    # 2. needs_thing
    assert not commitment.verify_leave(
        {"reason": "needs_thing", "about": "practice dagger"}, exp, lacks_item=True
    )[0]
    assert not commitment.verify_leave(
        {"reason": "needs_thing", "about": "Sigil Key"}, exp, lacks_item=True, item_in_region=True
    )[0]
    assert not commitment.verify_leave(
        {"reason": "needs_thing", "about": "Sigil Key"}, exp, lacks_item=False
    )[0]
    assert commitment.verify_leave(
        {"reason": "needs_thing", "about": "Azura's Glow Dust"},
        exp,
        lacks_item=True,
        item_required=True,
        item_in_region=False,
    )[0]

    # 3. needs_hour
    assert not commitment.verify_leave({"reason": "needs_hour", "about": "shop closed"}, exp)[0]
    assert commitment.verify_leave(
        {"reason": "needs_hour", "about": "shop opens at 9"}, exp, had_wait_later=True
    )[0]

    # 4. too_strong
    assert not commitment.verify_leave({"reason": "too_strong", "about": "scamp"}, exp, player_level=5)[0]
    assert commitment.verify_leave(
        {"reason": "too_strong", "about": "Xivilai"}, exp, combat_deficit=True
    )[0]
    sample_loss = [{"cell": "00014E8B", "place": "The Fume Vaults", "level": 5, "reason": "dead"}]
    assert commitment.verify_leave(
        {"reason": "too_strong", "about": "died here"}, exp, player_level=5, losses=sample_loss
    )[0]
    assert commitment.verify_leave(
        {"reason": "too_strong", "about": "died here"}, exp, player_level=6, losses=sample_loss
    )[0]
    assert not commitment.verify_leave(
        {"reason": "too_strong", "about": "outgrown"}, exp, player_level=7, losses=sample_loss
    )[0]
    alive_loss = [{**sample_loss[0], "alive": True}]
    assert not commitment.verify_leave(
        {"reason": "too_strong", "about": "alive loss"}, exp, player_level=5, losses=alive_loss
    )[0]

    # 5. no_way_left
    assert not commitment.verify_leave(
        {"reason": "no_way_left", "about": "blocked"}, exp, untried_ways=["Door 000475F4"]
    )[0]
    assert commitment.verify_leave(
        {"reason": "no_way_left", "about": "all doors dead-end"}, exp, untried_ways=()
    )[0]

    # 6. compass
    assert not commitment.verify_leave({"reason": "compass", "about": "dislike"}, exp)[0]
    assert commitment.verify_leave(
        {"reason": "compass", "about": "murder forbidden"}, exp, alignment_refused=True
    )[0]


def test_surrender_resets_when_new_untried_way_appears_and_allows_after_two_identical_refusals():
    exp = commitment.Expedition(
        quest=ALLIES, entry=ALLIES_ENTRY, kind="oblivion", root_cell="00014E8B"
    )
    f = focus.Focus(ALLIES, ALLIES_ENTRY)
    j = {ALLIES: ALLIES_ENTRY}

    v1 = f.admit_leave(expedition=exp, journal=j, untried_ways=["Door A"])
    assert not v1.allowed and not v1.surrender and exp.rejections == 1

    # New untried way appears -> streak resets instead of counting toward surrender!
    v_new = f.admit_leave(expedition=exp, journal=j, untried_ways=["Door A", "Door B"])
    assert not v_new.allowed and not v_new.surrender and exp.rejections == 1

    # Second identical refusal with zero new ways -> still refused (rejections == 2)
    v2 = f.admit_leave(expedition=exp, journal=j, untried_ways=["Door A", "Door B"])
    assert not v2.allowed and not v2.surrender and exp.rejections == 2

    # Third identical attempt after 2 refusals with zero new ways -> bounded surrender!
    v3 = f.admit_leave(expedition=exp, journal=j, untried_ways=["Door A", "Door B"])
    assert v3.allowed and v3.surrender


# --- 7. Scoped & deduplicated doubt ---

def test_scoped_and_deduplicated_doubt_suppresses_same_basis_repeat(flying):
    assert "something more important" not in pilot.ASKS["new_plan"]
    door_key = "door_Door_0000CCCC"
    seen = {"nearby": [life.DOOR]}
    refs = {life.DOOR["ref"]}
    picks = [life._unsure(door_key, 0.85, new_plan=0.8) for _ in range(5)]
    s, p = flying(life._Mind(*picks), life._Planner(_plan_reply(ALLIES, {"type": "travel", "query": "Keep"})))
    p.plan = pilot.Plan("Climb.", [life._travel("Chapel", tries=1)], turn=3, journal=p._journal())

    # Turn 10: 1st doubt -> gated by DOUBTS=2
    p.consult(seen, 10, "", nearby_refs=refs)
    assert p._wish is None
    # Turn 11: 2nd doubt -> fires NOT_FIT once for (plan.turn=3, step_idx=0, basis)
    p.consult(seen, 11, "", nearby_refs=refs)
    assert p._wish == pilot.NOT_FIT

    # Clear `_wish` without changing plan/step/cell/progress -> duplicate doubt on same basis is suppressed!
    p._wish = None
    p.consult(seen, 12, "", nearby_refs=refs)
    assert p._wish is None
    p.consult(seen, 13, "", nearby_refs=refs)
    assert p._wish is None

    # Real change in basis (cell changed) -> doubt can fire again after DOUBTS=2!
    s.cur["cell_id"] = "00099999"
    p._doubts = 1
    p.consult(seen, 14, "", nearby_refs=refs)
    assert p._wish == pilot.NOT_FIT


# --- 8. `moves._chores` gating & `errands` protection during active expedition ---

def test_moves_chores_suppresses_town_chores_in_expedition_while_keeping_safety_and_hammer_repair():
    goals = {
        "open": [
            {"goal": "Practice", "how": "Use practice."},
            {"goal": "Spar", "how": "Use spar."},
            {"goal": "Brew", "how": "Use brew."},
            {"goal": "Gather", "how": "Use gather."},
            {"goal": "Condition", "how": "Use repair."},
        ]
    }
    base_seen = {
        "your_goals": goals,
        "ballast": {"items": ["Iron Cuirass"]},
        "broken_gear": ["Steel Helmet"],
        "injury": {"missing_hp": 40},
    }
    # In expedition WITHOUT hammers: town chores & ballast suppressed; heal + broken_gear kept
    no_hammers = M.listed({**base_seen, "expedition_active": True, "hammers_carried": False})
    keys_no_hammers = {m.key for m in no_hammers}
    assert {"heal", "open_pack"} <= keys_no_hammers
    suppressed = {"practice_now", "spar_now", "brew_now", "gather_now", "repair_now", "lighten"}
    assert not (keys_no_hammers & suppressed)

    # In expedition WITH hammers & safe: in-place `repair_now` IS allowed (including lowercase hex id)!
    with_hammers = M.listed({**base_seen, "expedition_active": True, "hammers_carried": True})
    assert "repair_now" in {m.key for m in with_hammers}
    with_lower_hex = M.listed({
        **base_seen,
        "expedition_active": True,
        "possessions": {"items": [{"id": "0x0000000c", "count": 2}]},
    })
    assert "repair_now" in {m.key for m in with_lower_hex}

    # Over-encumbered in expedition: mandatory `lighten` (`drop`) + `open_pack` ARE allowed!
    heavy = M.listed({
        **base_seen,
        "expedition_active": True,
        "hammers_carried": False,
        "over_encumbered": {"over_by": 25},
    })
    heavy_by_key = {m.key: m for m in heavy}
    assert heavy_by_key["lighten"].action == {"type": "drop"} and "open_pack" in heavy_by_key


def test_errands_protects_active_expedition_errand_against_chore_clobber_and_done(monkeypatch):
    s = SimpleNamespace(_stash={})
    monkeypatch.setattr(
        "vibqa.play.quest_log.current", lambda sess: {ALLIES: ALLIES_ENTRY, PARANOIA: "Watch."}
    )
    orig = "Allies for Bruma: ascend Sigil Keep and take the Sigil Stone."
    assert errands.take(s, orig) == orig

    exp = commitment.Expedition(
        quest=ALLIES, entry=ALLIES_ENTRY, kind="oblivion", root_cell="00014E8B"
    )
    commitment.store_session_expedition(s, exp)
    errands.protect_expedition(s, active=True)

    # Practice weapon / stash / other-quest errands cannot clobber it mid-expedition!
    assert errands.take(s, "Fast travel to Fighters Guild Tower and stash withdraw practice dagger.") is None
    assert errands.take(s, "Paranoia: meet Glarthir behind the chapel at midnight.") is None
    assert errands.take(s, "done") is None
    assert errands.view(s)["errand"] == orig

    # Legitimate update for the active expedition itself DOES update it!
    updated = "Allies for Bruma: cross upper bridge 000475F4 into Sigillum Sanguis."
    assert errands.take(s, updated) == updated
    assert errands.view(s)["errand"] == updated

    # Once expedition closes, normal errand lifecycle resumes
    commitment.store_session_expedition(s, None)
    errands.protect_expedition(s, active=False)
    assert errands.take(s, "done") == "done" and errands.view(s) is None


# --- 9. Strict JSON schema, prompts, WAITS/FOR, and `on_commitment_change` lifecycle ---

def _assert_strict_openai_object(node: dict) -> int:
    """Recursively verify `additionalProperties: False` and `required == list(properties)`."""
    if "anyOf" in node:
        total_nulls = 0
        for sub in node["anyOf"]:
            if sub == {"type": "null"}:
                total_nulls += 1
            else:
                total_nulls += _assert_strict_openai_object(sub)
        assert total_nulls <= 1, f"Duplicate null branch in union: {node}"
        return total_nulls
    if node.get("type") == "array":
        _assert_strict_openai_object(node["items"])
        return 0
    if node.get("type") == "object":
        assert node.get("additionalProperties") is False, f"Missing additionalProperties=False: {node}"
        props = node.get("properties") or {}
        req = node.get("required") or []
        assert req == list(props), f"required {req} != properties {list(props)}"
        for val in props.values():
            _assert_strict_openai_object(val)
    return 0


def test_prompts_waits_for_and_strict_closed_plan_schema():
    assert set(pilot.WAITS) <= set(pilot.FOR)
    assert {Until.KEY, Until.LATER, Until.SUPPLIED, Until.OPEN, Until.SAFE, Until.HEALED} <= set(pilot.WAITS)

    assert "a step of it has failed" not in minds.PLANNER
    assert "when to break off" not in minds.PLANNER
    assert "change the\nway, not the aim" in minds.PLANNER or "change the way, not the aim" in minds.PLANNER
    assert "Never write a\n  separate step to activate a lift switch" in minds.PLANNER or (
        "separate step to activate a lift switch" in minds.PLANNER
    )
    assert "`leaves`" in minds.PLANNER and "`aside`" in minds.PLANNER
    assert "Only when no `quest_under_way` holds you:" in PREPARATION_PROMPT

    strict = codex_driver.closed_schema(minds.closed_plan())
    _assert_strict_openai_object(strict)
    assert strict["required"][-1] == "steps"
    assert {"type": "null"} in strict["properties"]["leaves"]["anyOf"]


def test_on_commitment_change_emits_acquire_advance_pause_resume_and_close(flying, monkeypatch):
    journal_map = {ALLIES: ALLIES_ENTRY}
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: journal_map)
    events: list[dict] = []
    s, p = flying(life._Mind())
    s._stash = {"containers": {}}
    s.decision_stats = SimpleNamespace(
        on_planner_event=lambda **kw: None,
        on_commitment_change=lambda **kw: events.append(kw),
    )
    in_gate = [True]
    s.world = SimpleNamespace(behind_gate=lambda cid: in_gate[0])
    s.cur.update(cell_id="00014E8B", cflags=1)
    p.focus = focus.Focus(ALLIES, ALLIES_ENTRY)

    p._sync_expedition({}, 1)
    assert [e["event"] for e in events] == ["acquire"]

    # Enter connected tower cell -> advance
    s.cur["cell_id"] = "000340A1"
    p._sync_expedition({}, 2)
    assert events[-1]["event"] == "advance"

    # Enemy appears -> pause; enemy defeated -> resume
    foe_active = [True]
    monkeypatch.setattr(p, "_foes", lambda: foe_active[0])
    p._sync_expedition({}, 3)
    assert events[-1]["event"] == "pause" and events[-1]["blocker"] == "combat"
    foe_active[0] = False
    p._sync_expedition({}, 4)
    assert events[-1]["event"] == "resume"

    # Gate closed / back in Tamriel -> close
    in_gate[0] = False
    s.cur["cell_id"] = "00009777"
    p._sync_expedition({}, 5)
    assert events[-1]["event"] == "close" and p.expedition is None


@pytest.mark.parametrize("exit_mode", ["surrender", "needs_thing", "too_strong"])
def test_dismissed_expedition_does_not_immediately_reacquire_in_same_cell_until_new_site_or_journal_move(
    flying, monkeypatch, exit_mode
):
    journal_map = {ALLIES: ALLIES_ENTRY, PARANOIA: "Meet Glarthir."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: journal_map)
    events: list[dict] = []

    leave_leaves = (
        None
        if exit_mode == "surrender"
        else {"reason": "needs_thing", "about": "Azura's Glow Dust"}
        if exit_mode == "needs_thing"
        else {"reason": "too_strong", "about": "Xivilai pack"}
    )
    depart_plan = _plan_reply(
        PARANOIA,
        {"type": "fast_travel", "query": "Skingrad"},
        leaves=leave_leaves,
    )
    plans = [depart_plan, depart_plan] if exit_mode == "surrender" else [depart_plan]
    s, p = flying(life._Mind(), life._Planner(*plans))
    s._stash = {"containers": {}}
    s.saved_stats = {"level": 6}
    s.decision_stats = SimpleNamespace(
        on_planner_event=lambda **kw: None,
        on_commitment_change=lambda **kw: events.append(kw),
    )
    s.world = SimpleNamespace(behind_gate=lambda cid: cid in ("00014E8B", "000340A1", "00027442"))
    s.cur.update(cell_id="00014E8B", cflags=1)
    p.focus = focus.Focus(ALLIES, ALLIES_ENTRY)
    p._sync_expedition({}, 1)
    assert p.expedition is not None and p.expedition.id == "allies_for_bruma:00014E8B"
    p.expedition.note_cell("000340A1")
    p.plan = pilot.Plan(
        "Climb gate.", [pilot.Step({"type": "travel", "query": "Sigil Stone"}, "go")], turn=1,
        journal=p._journal(),
    )

    if exit_mode == "needs_thing":
        monkeypatch.setattr("vibqa.play.belongings.lacks", lambda sess, item: True)
        monkeypatch.setattr(
            "vibqa.play.errands.in_the_pack",
            lambda sess, entry: {"you_carry": {}, "not_in_your_pack": ["Azura's Glow Dust"]},
        )
    elif exit_mode == "too_strong":
        s.opt.career = {
            "losses": [{"cell": "00014E8B", "place": "Chorrol Gate", "level": 5, "reason": "dead"}]
        }

    # Empty untried_ways so surrender happens on 2nd attempt (after 1 rejection)
    monkeypatch.setattr(
        p, "_open_ways", lambda cells, target=None: {"untried": [], "way_left": None, "way_back_later": None}
    )

    if exit_mode == "surrender":
        _run_planner_cycle(p, 5, wish=pilot.NOT_FIT)
        assert p.expedition is not None and events[-1]["event"] == "reject_leave"
        _run_planner_cycle(p, 6)
        assert p.expedition is None and events[-1]["event"] == "surrender"
    else:
        _run_planner_cycle(p, 5, wish=pilot.NOT_FIT)
        assert p.expedition is None and events[-1]["event"] == "close"

    count_after_leave = len(events)
    # Next consult/_sync_expedition in the SAME cell (and other cell of same region) with SAME journal entry:
    # MUST NOT re-acquire the dismissed expedition!
    p.focus = focus.Focus(ALLIES, ALLIES_ENTRY)
    p._sync_expedition({}, 7)
    assert p.expedition is None and len(events) == count_after_leave
    s.cur["cell_id"] = "000340A1"
    p._sync_expedition({}, 8)
    assert p.expedition is None and len(events) == count_after_leave

    # Entering a DIFFERENT gate/cell (`00027442`) DOES re-enable acquisition!
    s.cur["cell_id"] = "00027442"
    p._sync_expedition({}, 9)
    assert p.expedition is not None and p.expedition.id == "allies_for_bruma:00027442"
    assert events[-1]["event"] == "acquire"

    # Dismiss `00027442`, stay in `00027442`, then advance journal entry -> re-enables acquisition in place!
    p._dismissed_expedition = commitment.dismiss_expedition(s, p.expedition)
    p.expedition = None
    commitment.store_session_expedition(s, None)
    p._sync_expedition({}, 10)
    assert p.expedition is None  # still suppressed while entry unchanged
    journal_map[ALLIES] = "Find the Great Sigil Stone inside the Anvil Gate."
    p._sync_expedition({}, 11)
    assert p.expedition is not None and p.expedition.id == "allies_for_bruma:00027442"


def test_lookup_only_reply_with_empty_steps_does_not_emit_reject_leave(flying, monkeypatch):
    journal_map = {ALLIES: ALLIES_ENTRY, PARANOIA: "Meet Glarthir."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: journal_map)
    events: list[dict] = []

    lookup_reply = {
        "strategy": "check",
        "steps": [],
        "look_up": [{"topic": "guide", "query": ALLIES}],
    }
    bad_other_quest_lookup = {
        "strategy": "switch",
        "quest": PARANOIA,
        "steps": [],
        "look_up": [{"topic": "guide", "query": PARANOIA}],
    }
    s, p = flying(life._Mind(), life._Planner(lookup_reply, bad_other_quest_lookup))
    s._stash = {"containers": {}}
    s._skill_for = lambda action: (lambda: {"guide": "Climb Tsunami."})
    s.decision_stats = SimpleNamespace(
        on_planner_event=lambda **kw: None,
        on_commitment_change=lambda **kw: events.append(kw),
    )
    p.focus = focus.Focus(ALLIES, ALLIES_ENTRY)
    p.expedition = commitment.Expedition(
        quest=ALLIES, entry=ALLIES_ENTRY, kind="oblivion", root_cell="00014E8B"
    )
    commitment.store_session_expedition(s, p.expedition)
    orig_step = pilot.Step({"type": "travel", "query": "Sigil Stone"}, "close gate")
    p.plan = pilot.Plan("Stay in gate.", [orig_step], turn=1, journal=p._journal())

    # 1. Pure read-only look_up with omitted quest -> NO reject_leave, plan & expedition preserved!
    _run_planner_cycle(p, 5, wish=pilot.NOT_FIT)
    assert not any(e["event"] == "reject_leave" for e in events)
    assert p.expedition is not None and p.expedition.id == "allies_for_bruma:00014E8B"
    assert p.plan.strategy == "Stay in gate."
    assert len(p.looked_up) == 1 and "Climb Tsunami." in p.looked_up[0]["answer"]

    # 2. look_up reply explicitly naming a DIFFERENT quest -> STILL caught by _strays (`reject_leave`)!
    _run_planner_cycle(p, 6)
    assert any(e["event"] == "reject_leave" for e in events)


# --- 10. AI-1103 carried-scroll `cast` & AI-1101 speaking/barred door `it_said` ---

def test_cast_in_vain_mentions_carried_scrolls_and_planner_documents_scrolls(flying, monkeypatch):
    _, p = flying(life._Mind())
    monkeypatch.setattr(pilot.quest_uses, "castable", lambda session, what: False)
    step = pilot.Step({"type": "cast", "item": "Scroll of Unlocking"}, "open lock")
    assert p._in_vain(step, {}) == (
        "no open quest gave her a spell of that name to cast, "
        "she knows no self-spell or power of that name, "
        "she carries no scroll of that name for herself, "
        "and it opens no lock before her"
    )
    flat = " ".join(minds.PLANNER.split())
    assert "one of her own spells or powers that works on herself" in flat
    assert "Do not write wear before attack for a quest weapon or arrow that kills in one hit" in flat
    assert "reads a carried scroll that works on herself or by script" in flat
    assert "casts a spell or scroll that opens the lock before her" in flat
    assert "stays beside a teacher under water for a trial of breath" in flat


def test_situation_runner_forwards_it_said_from_onward_into_compiled_obs(flying, monkeypatch):
    from vibqa.play.situation_v1 import runner as sit_runner

    s, p = flying(life._Mind())
    refusal = {
        "said": "It appears that Agarmir is home, and the door is barred.",
        "hint": "Agarmir: Market District 16-20 h. Wait until he leaves.",
    }

    def fake_onward(session, mobs, note):
        mobs["it_said"] = refusal
        return None

    captured: list[dict] = []
    monkeypatch.setattr(sit_runner.onward, "decide", fake_onward)
    monkeypatch.setattr(
        p,
        "consult",
        lambda seen, turn, note, **kw: (
            captured.append(dict(seen)),
            ({"action": {"type": "wait", "ms": 500.0}, "why": "w", "note": "n"}, {"source": "obvious"}),
        )[1],
    )
    p.decide({"mode": "game", "nearby": []}, 1, "")
    assert len(captured) == 1
    assert captured[0]["it_said"] == refusal
    assert "IT SAID:" in pilot.brief(captured[0], "goal", None, [])


def test_judge_converts_arrived_with_it_said_into_refused_until_later_and_keeps_on_quest(
    flying, monkeypatch
):
    quest_title = "Unfriendly Competition"
    entry_text = "Search Agarmir's house while he is away."
    monkeypatch.setattr(pilot.quest_log, "current", lambda s: {quest_title: entry_text})
    _, p = flying(life._Mind())
    p.focus = focus.Focus(quest_title, entry_text)
    step = pilot.Step({"type": "travel", "query": "Agarmir's House"}, "enter basement")
    p.plan = pilot.Plan("Enter Agarmir's house.", [step], turn=1, journal=p._journal())
    seen = {
        "it_said": {
            "said": "It appears that Agarmir is home, and the door is barred.",
            "hint": "Agarmir: Market District 16-20 h. Try while he is out.",
        }
    }

    # Try 1: arrived at barred speaking door -> converted to refused (not marked done!)
    p._doing = (M.same(step.action), "travel", step)
    p._ends = ["searched", "arrived"]
    p._judge(2, seen)
    assert step.state == "open" and step.tries == 1
    assert "-> refused, and said: It appears that Agarmir is home" in p.since_plan[-1]
    assert "Market District 16-20 h" in p.since_plan[-1]
    assert p._on_quest() is True

    # Try 2: hits TRIES -> step.state == "failed" with step.until == Until.LATER, keeping _on_quest() True!
    p._doing = (M.same(step.action), "travel", step)
    p._ends = ["arrived"]
    p._judge(3, seen)
    assert step.state == "failed" and step.until is Until.LATER
    assert p._on_quest() is True


def test_expedition_here_trusts_none_from_afoot_expedition_when_world_has_site(flying, monkeypatch):
    s, p = flying(life._Mind())
    s.world = SimpleNamespace(
        site=lambda cid: frozenset({cid}),
        behind_gate=lambda cid: True,
    )
    s.cur["cell_id"] = "00014D5E"
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: {"Allies for Bruma": "Close the gate."})
    monkeypatch.setattr(pilot.afoot, "expedition", lambda _s, _obs, _q=None: None)
    assert p._expedition_here(s.cur, "Allies for Bruma") is None


# --- 11. AI-1116 site-scoped expedition close, AI-1117 travel choice done, AI-1114 silent quest refusal ---

def test_sync_expedition_scopes_region_to_site_and_closes_on_left_site_and_standstill(flying, monkeypatch):
    q_corr = "Corruption and Conscience"
    entry_corr = "Meet Garrus at Cheydinhal Bridge Inn."
    inn_cells = {"00030213", "00030214"}
    anvil_cells = {"00017890", "00022222"}
    spaces = {
        "00030213": (0, 100),
        "00030214": (0, 100),
        "00017890": (0, 200),
        "00022222": (0, 300),
        "00008321": (1, 1),  # exterior Anvil
        "00009777": (1, 1),  # exterior doorstep
    }
    sites = {
        "00030213": frozenset({(0, 100)}),
        "00030214": frozenset({(0, 100)}),
        "00017890": frozenset({(0, 200)}),
        "00022222": frozenset({(0, 300)}),
    }
    world = SimpleNamespace(
        site=lambda cid: sites.get(commitment.norm_cell(cid), frozenset()),
        space_of=lambda cid: spaces.get(commitment.norm_cell(cid)),
        doors_between=lambda a, b: {
            commitment.norm_cell(a),
            commitment.norm_cell(b),
        } == {"00009777", "00030213"},
        behind_gate=lambda cid: False,
    )
    silent_map: dict[str, str] = {}
    journal_map = {q_corr: entry_corr, "Where Spirits Have Lease": "Go to Benirus Manor."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: journal_map)
    monkeypatch.setattr(pilot.quest_spots, "silent", lambda _s, title: silent_map.get(title, ""))
    monkeypatch.setattr(pilot.afoot, "expedition", lambda _s, _obs, _q=None: None)

    s, p = flying(life._Mind())
    s.world = world
    events: list[dict] = []
    monkeypatch.setattr(
        p,
        "_emit_commitment",
        lambda ev, turn, **kw: events.append({"event": ev, "turn": turn, **kw}),
    )

    def make_exp() -> commitment.Expedition:
        return commitment.Expedition(
            quest=q_corr,
            entry=entry_corr,
            kind="city_interior",
            root_cell="00030213",
            origin_cell="00009777",
        )

    # Same Cheydinhal Inn site room is added to region_cells
    p.expedition = make_exp()
    p.focus = focus.Focus(q_corr, entry_corr)
    s.cur.update(cell_id="00030214", cell="Cheydinhal Bridge Inn Basement", is_interior=True)
    p._sync_expedition({}, 10)
    assert p.expedition is not None and p.expedition.region_cells == sorted(inn_cells)

    # Stepping out onto its own doorstep while focused on the same quest keeps it open
    s.cur.update(cell_id="00009777", cell="Cheydinhal", is_interior=False)
    p._sync_expedition({}, 11)
    assert p.expedition is not None

    # Entering an unrelated Anvil interior does NOT add it and closes with left_site
    s.cur.update(cell_id="00017890", cell="The Count's Arms", is_interior=True)
    p._sync_expedition({}, 12)
    assert p.expedition is None
    assert events[-1]["event"] == "close" and events[-1]["reason"] == "left_site"
    saved_exp = commitment.session_expedition(s)
    assert not (set(anvil_cells) & set(saved_exp.region_cells if saved_exp else ()))

    # Outdoors in another region closes with left_site
    p.expedition = make_exp()
    s.cur.update(cell_id="00008321", cell="Anvil", is_interior=False)
    p._sync_expedition({}, 13)
    assert p.expedition is None
    assert events[-1]["event"] == "close" and events[-1]["reason"] == "left_site"

    # Standstill closes immediately with standstill reason
    p.expedition = make_exp()
    silent_map[q_corr] = "Garrus Darellium is absent after 42 visits"
    s.cur.update(cell_id="00030213", cell="Cheydinhal Bridge Inn", is_interior=True)
    p._sync_expedition({}, 14)
    assert p.expedition is None
    assert events[-1]["event"] == "close" and events[-1]["reason"].startswith("standstill")


def test_travel_to_person_ending_in_ask_choice_marks_step_done_without_exhausting_told(flying, monkeypatch):
    s, p = flying(life._Mind())
    step = pilot.Step({"type": "travel", "query": "Velwyn Benirus"}, "talk to Velwyn")
    follow_ask = pilot.Step({"type": "ask", "ref": "00014720"}, "ask Velwyn")
    p.plan = pilot.Plan("Escort Velwyn.", [step, follow_ask], turn=1, journal=p._journal())
    p._doing = (M.same(step.action), "travel", step)
    p._ends = []
    p._spoke = None

    monkeypatch.setattr(p, "_on_the_way", lambda _res: None)
    p._hear({
        "last": {
            "action": "ask",
            "result": {
                "outcome": "choice",
                "speaker": {"ref": "00014720", "name": "Velwyn Benirus"},
                "choose": ["Yes, let's continue.", "No, wait here a moment."],
            },
        },
        "menu": {"kind": "dialogue"},
    })
    assert p._spoke == "00014720"
    assert "00014720" not in p._told
    p._judge(2, {})
    assert step.state == "done"
    assert step.cut == 0
    assert follow_ask.state == "open"


def test_take_plan_refuses_explicit_silent_quest_but_allows_chore_mentioning_it_in_strategy(
    flying, monkeypatch
):
    q_dead = "Corruption and Conscience"
    entry_dead = "Meet Garrus at Cheydinhal Bridge Inn."
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: {q_dead: entry_dead})
    monkeypatch.setattr(
        pilot.quest_spots,
        "silent",
        lambda _s, title: "Garrus Darellium is disabled" if title == q_dead else "",
    )
    dead_reply = _plan_reply(q_dead, {"type": "travel", "query": "Cheydinhal Bridge Inn"})
    ok_reply = {
        "strategy": f"Leaving {q_dead} alone while Garrus is absent; look for new work.",
        "steps": [{"action": {"type": "survey", "query": "inn"}, "why": "find rumor"}],
    }
    s, p = flying(life._Mind(), life._Planner(dead_reply, ok_reply))
    p.focus = focus.Focus(q_dead, entry_dead)

    # Plan explicitly naming the silent quest is refused and clears focus
    _run_planner_cycle(p, 5, wish="initial")
    assert p.plan is None
    assert p.focus is None
    assert q_dead in (p._wish or "")
    assert "standstill" in (p._wish or "")

    # Subsequent plan with omitted quest mentioning the silent quest in strategy is accepted
    _run_planner_cycle(p, 6)
    assert p.plan is not None and len(p.plan.steps) == 1
    assert p.plan.steps[0].action == {"type": "survey", "query": "inn"}


# --- 12. AI-1120 locked door & staircase Z-shift false `stale_premise_dropped` fixes ---

def test_ai1120_turning_away_from_locked_door_does_not_drop_recovery_plan(flying, monkeypatch):
    """vanilla_new_knight_036 t=163: turning to Hal-Liurz or an unrelated open door keeps the plan."""
    monkeypatch.setattr(pilot.lifts, "in_transit", lambda session, obs=None: None, raising=False)
    monkeypatch.setattr(pilot.skills, "locked_target", lambda obs: None)
    good_plan = _plan_reply(
        None,
        {"type": "ask", "query": "Hal-Liurz"},
        {"type": "listen"},
        {"type": "ask", "query": "Janus Hassildor"},
    )
    s, p = flying(life._Mind(), life._Planner(good_plan))
    s.cur.update(cell_id="00034AAA", pos=[10.0, 20.0, 0.0])
    old_step = pilot.Step({"type": "travel", "query": "Janus Hassildor"}, "meet count", state="failed")
    p.plan = pilot.Plan("Wait for Count.", [old_step], turn=1, journal=p._journal())
    p._asked = (163, f"{pilot.FAILED}travel Janus Hassildor (locked_door)", p._journal())
    p._asked_in = "00034AAA"
    p._asked_z = 0.0
    p._asked_step_idx = 0
    p._asked_locked_ref = "00034567"

    # Looking at an NPC (no target door) and looking at a DIFFERENT open door must NOT drop the plan
    seen_npc = {"target": {"ref": "00022222", "type": "NPC_", "name": "Hal-Liurz"}}
    seen_other_door = {"target": {"ref": "00099999", "type": "DOOR", "door_state": "open"}}
    assert p._stale_premise_cleared(p._asked[1], seen_npc) is None
    assert p._stale_premise_cleared(p._asked[1], seen_other_door) is None

    # Full planner cycle adopts the Hal-Liurz plan instead of dropping it
    p._wish = p._asked[1]
    monkeypatch.setattr(pilot.skills, "locked_target", lambda obs: {"ref": "00034567"})
    p._wake_planner(seen_npc, 163)
    assert p.planning is not None and p.planning.done.wait(3)
    monkeypatch.setattr(pilot.skills, "locked_target", lambda obs: None)
    p._poll_planner()
    p._take_plan(164, seen_other_door)
    assert [st.action.get("type") for st in p.plan.steps] == ["ask", "listen", "ask"]
    assert [st.action.get("query") for st in p.plan.steps] == [
        "Hal-Liurz",
        None,
        "Janus Hassildor",
    ]


def test_ai1120_same_locked_door_open_or_crossed_still_clears_premise(flying, monkeypatch):
    monkeypatch.setattr(pilot.lifts, "in_transit", lambda session, obs=None: None, raising=False)
    monkeypatch.setattr(pilot.skills, "locked_target", lambda obs: None)
    s, p = flying(life._Mind())
    s.cur.update(cell_id="00034AAA", pos=[0.0, 0.0, 0.0])
    p._asked_in = "00034AAA"
    p._asked_z = 0.0
    p._asked_locked_ref = "00034567"

    seen_same_open = {
        "nearby": [{"ref": "00034567", "type": "DOOR", "door_state": "open"}],
    }
    assert (
        p._stale_premise_cleared(f"{pilot.FAILED}travel Janus Hassildor (locked_door)", seen_same_open)
        == "door_opened"
    )

    s.world = SimpleNamespace(doors_between=lambda a, b: ["00034567"] if a != b else [])
    s.cur["cell_id"] = "00034BBB"
    assert (
        p._stale_premise_cleared(f"{pilot.FAILED}travel Janus Hassildor (locked_door)", {})
        == "door_crossed"
    )


@pytest.mark.parametrize(
    "why",
    [
        f"{pilot.FAILED}ask Janus Hassildor Aid for Bruma (locked_door)",
        f"{pilot.FAILED}travel Din's Ashes (shut_gate)",
        f"{pilot.FAILED}go to 0004B6C6 (wrong_floor)",
        f"{pilot.FAILED}attack 000148C9 (refused)",
        f"{pilot.FAILED}go to 000475F4 (lift_away)",
    ],
)
def test_ai1120_stairs_height_delta_never_triggers_lift_or_floor_changed_without_lift(
    flying, monkeypatch, why
):
    """Climbing >= 120 units on stairs/hills without an active lift must not drop a plan."""
    monkeypatch.setattr(pilot.lifts, "in_transit", lambda session, obs=None: None, raising=False)
    monkeypatch.setattr(pilot.lifts, "here", lambda session: [], raising=False)
    s, p = flying(life._Mind())
    s.cur.update(cell_id="00034AAA", pos=[0.0, 0.0, 260.0])
    p._asked_in = "00034AAA"
    p._asked_z = 0.0
    p._asked_locked_ref = None
    assert p._lift_in_transit(s.cur) is None
    assert p._stale_premise_cleared(why, {}) is None


# --- 13. AI-1122 out-of-sight `go_to` refs & un-offerable plan steps ---

def test_ai1122_out_of_sight_go_to_becomes_travel_by_ref_and_advances_to_loot(flying):
    """batch1_knight_207: rejoin_path moved Urzara away from clam bed 000A7ACE."""
    clam = {"ref": "000A7ACE", "type": "CONT", "name": "Clams", "dist": 120.0}
    s, p = flying(life._Mind("plan_1", "plan_1", "plan_1"))
    s.world = SimpleNamespace(
        _placed={0x000A7ACE: object()},
        _person_record=lambda _rid: None,
        placed_name=lambda ref: "Clams" if ref == "000A7ACE" else None,
    )
    s.name_of = lambda _ref, _base: None
    go_clam = pilot.Step({"type": "go_to", "ref": "000A7ACE", "past_enemies": True}, "reach clams")
    loot_clam = pilot.Step({"type": "loot", "ref": "000A7ACE"}, "take pearl")
    p.plan = pilot.Plan("Gather fifth pearl.", [go_clam, loot_clam], turn=1, journal=p._journal())

    # Out of sight: rewritten to travel {"query": "000A7ACE", "past_enemies": True} standing for go_clam
    reply, _ = p.consult({"nearby": []}, 1, "", nearby_refs=set())
    assert reply["action"] == {"type": "travel", "query": "000A7ACE", "past_enemies": True}
    assert "Clams" in reply["why"]
    assert p._stands_for[M.same(reply["action"])] is go_clam

    # Container arrival completes go_clam directly so loot runs next turn
    s.cur = {**s.cur, "nearby": [clam]}
    p._hear({"last": {"action": "travel", "result": {"outcome": "arrived"}}})
    p._judge(2)
    assert go_clam.state == "done"

    reply2, _ = p.consult({"nearby": [clam]}, 2, "", nearby_refs={"000A7ACE"})
    assert reply2["action"] == {"type": "loot", "ref": "000A7ACE"}

    # Unactivated nearby ACTI gets one final go_to pass on arrived, then marks done
    handle = {"ref": "0003CE98", "type": "ACTI", "name": "Turn Handle", "dist": 120.0}
    s.world._placed[0x0003CE98] = object()
    go_acti = pilot.Step({"type": "go_to", "ref": "0003CE98"}, "pull handle")
    p.plan = pilot.Plan("Open gate.", [go_acti], turn=1, journal=p._journal())
    r_acti, _ = p.consult({"nearby": []}, 3, "", nearby_refs=set())
    assert r_acti["action"] == {"type": "travel", "query": "0003CE98"}
    s.cur = {**s.cur, "nearby": [handle]}
    p._hear({"last": {"action": "travel", "result": {"outcome": "arrived"}}})
    p._judge(4)
    assert go_acti.state == "open" and go_acti.cut == 1
    r_final, _ = p.consult({"nearby": [handle]}, 4, "", nearby_refs={"0003CE98"})
    assert r_final["action"] == {"type": "go_to", "ref": "0003CE98"}
    p._hear({"last": {"action": "go_to", "result": {"outcome": "arrived"}}})
    p._judge(5)
    assert go_acti.state == "done"


@pytest.mark.parametrize(
    "action, expected_fragment",
    [
        ({"type": "loot", "ref": "000A7ACE"}, "not in nearby"),
        ({"type": "go_to", "ref": "FF002C47"}, "not in nearby"),
        ({"type": "go_to", "ref": "00DEADBE"}, "not in nearby"),
        ({"type": "loot", "query": "Clams"}, "query"),
    ],
)
def test_ai1122_unofferable_plan_step_fails_with_reason_and_wakes_planner(
    flying, action, expected_fragment
):
    bad_plan = _plan_reply(None, {"type": "survey", "query": "Clam Bed"})
    s, p = flying(life._Mind("plan_1"), life._Planner(bad_plan))
    s.world = SimpleNamespace(
        _placed={0x000A7ACE: object()},
        _person_record=lambda _rid: None,
        placed_name=lambda _ref: None,
    )
    bad_step = pilot.Step(action, "try bad step")
    follow_up = pilot.Step({"type": "survey", "query": "Clam Bed"}, "fallback")
    p.plan = pilot.Plan("Do step.", [bad_step, follow_up], turn=1, journal=p._journal())
    try:
        p.consult({"nearby": []}, 3, "", nearby_refs=set())
    except pilot.P.Overtaken:
        pass
    assert bad_step.state == "failed"
    assert any(expected_fragment in msg for msg in p.since_plan)
    assert p.planning is not None and p.planning.done.wait(3)
    assert p.minds.planner.asked[-1].startswith(pilot.FAILED)
    assert expected_fragment in p.minds.planner.asked[-1]
    assert any(expected_fragment in msg for msg in p.minds.planner.told[-1]["since_that_plan"])


def test_ai1122_negative_guards_menu_open_and_later_step_do_not_fail_prematurely(flying):
    s, p = flying(life._Mind("plan_1"))
    loot_step = pilot.Step({"type": "loot", "ref": "000A7ACE"}, "take pearl")
    travel_step = pilot.Step({"type": "travel", "query": "Clam Bed"}, "find bed")
    # Open menu must not fail in-world steps
    p.plan = pilot.Plan("Open.", [travel_step, loot_step], turn=1, journal=p._journal())
    p.consult({"menu": {"kind": "container", "options": []}}, 1, "", nearby_refs=set())
    assert travel_step.state == "open" and loot_step.state == "open"

    # Loot behind an open go_to (even with cut=1) must not fail before arrival
    go_step = pilot.Step({"type": "go_to", "ref": "000A7ACE"}, "reach bed", cut=1)
    s.world = SimpleNamespace(
        _placed={0x000A7ACE: object()},
        _person_record=lambda _rid: None,
        placed_name=lambda _ref: None,
    )
    p.plan = pilot.Plan("Reach and loot.", [go_step, loot_step], turn=1, journal=p._journal())
    reply, _ = p.consult({"nearby": []}, 2, "", nearby_refs=set())
    assert reply["action"] == {"type": "travel", "query": "000A7ACE"}
    assert go_step.state == "open" and loot_step.state == "open"


# --- 14. AI-1124 career `losses` backing `too_strong` & omitted-quest departure focus clear ---

def test_ai1124_brienne_howling_cave_losses_allow_too_strong_from_town_and_cave_at_next_level(
    flying, monkeypatch
):
    meridia = "Meridia"
    meridia_entry = "Go to Howling Cave and kill the necromancers."
    paranoia = "Paranoia"
    journal_map = {meridia: meridia_entry, paranoia: "Meet Glarthir in Skingrad."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: journal_map)
    monkeypatch.setattr(
        "vibqa.play.vision.where_it_goes_on",
        lambda _s, term: [{"cell": "0004609F"}] if term == "meridia" else [],
    )

    cave_losses = [
        {
            "cell": "00046016",
            "place": "Howling Cave",
            "foes": {"Dread Zombie": 2},
            "level": 21,
            "reason": "dead",
        },
        {
            "cell": "00046016",
            "place": "Howling Cave",
            "foes": {"Dread Zombie": 2},
            "level": 21,
            "reason": "dead",
        },
    ]

    def _space(cid):
        c = commitment.norm_cell(cid)
        if c in ("00046016", "0004609F"):
            return (False, 0x46016)
        if c == "00027D57":
            return (False, 0x27D57)
        return None

    def _site(cid):
        sp = _space(cid)
        return frozenset({sp}) if sp else frozenset()

    def _region(cid):
        return "Skingrad" if commitment.norm_cell(cid) == "00027D57" else ""

    omit_leave = {
        "strategy": "Postpone Meridia; sleep in Skingrad Mages Guild.",
        "steps": [{"action": {"type": "travel", "query": "bed"}, "why": "rest"}],
        "leaves": {"reason": "too_strong", "about": "Dread Zombies"},
    }
    leave_to_paranoia = _plan_reply(
        paranoia,
        {"type": "travel", "query": "Glarthir"},
        leaves={"reason": "too_strong", "about": "Dread Zombies"},
    )
    s, p = flying(life._Mind(), life._Planner(omit_leave, leave_to_paranoia))
    s._stash = {"containers": {}}
    s.saved_stats = {"level": 22}
    s.opt.career = {"losses": list(cave_losses)}
    s.world = SimpleNamespace(space_of=_space, site=_site, region=_region, behind_gate=lambda _c: False)

    # 1. Direct verify_leave from cave, from Skingrad Mages Guild, and with expedition=None at level 22
    exp_cave = commitment.Expedition(meridia, meridia_entry, "dungeon", "00046016")
    exp_guild = commitment.Expedition(meridia, meridia_entry, "city_interior", "00027D57")
    for exp in (exp_cave, exp_guild, None):
        ok, msg = commitment.verify_leave(
            {"reason": "too_strong", "about": "Dread Zombies"},
            exp,
            session=s,
            quest=meridia,
            journal=journal_map,
            player_level=22,
        )
        assert ok and "Howling Cave" in msg and "21" in msg

    # 2. Outgrown at level 23 -> refused
    ok_23, _ = commitment.verify_leave(
        {"reason": "too_strong", "about": "Dread Zombies"},
        exp_guild,
        session=s,
        quest=meridia,
        journal=journal_map,
        player_level=23,
    )
    assert not ok_23

    # 3. Broad city name ("Skingrad") never matches journal entry alone
    skingrad_loss = [{"cell": "00099999", "place": "Skingrad", "level": 21, "reason": "dead"}]
    assert commitment.deaths_at(
        s,
        quest=paranoia,
        journal=journal_map,
        level=21,
        losses=skingrad_loss,
    ) == []

    # 4. Omitted-quest departure closes expedition AND clears focus instead of re-pinning from strategy
    p.focus = focus.Focus(meridia, meridia_entry)
    p.expedition = exp_cave
    commitment.store_session_expedition(s, exp_cave)
    p.plan = pilot.Plan(
        "Cave.", [pilot.Step({"type": "go_to", "ref": "000460A0"}, "go")], turn=1, journal=p._journal()
    )
    _run_planner_cycle(p, 5, wish=pilot.NOT_FIT)
    assert p.expedition is None
    assert p.focus is None

    # 5. Leaving to Paranoia from Skingrad Mages Guild is also allowed at level 22
    p.focus = focus.Focus(meridia, meridia_entry)
    p.expedition = exp_guild
    commitment.store_session_expedition(s, exp_guild)
    p.plan = pilot.Plan(
        "Guild.", [pilot.Step({"type": "travel", "query": "bed"}, "rest")], turn=6, journal=p._journal()
    )
    _run_planner_cycle(p, 10, wish=pilot.NOT_FIT)
    assert p.expedition is None
    assert p.focus is not None and p.focus.quest == paranoia


def test_ai1124_in_session_death_records_into_career_losses_and_deaths_at_max_above(flying):
    s, p = flying(life._Mind())
    s.opt.career = None
    s.saved_stats = {"level": 21}
    s.world = SimpleNamespace(
        place=lambda cid: "Howling Cave" if cid == "00046016" else "",
        region=lambda cid: "West Weald" if cid in ("00046016", "00046017") else "Colovia",
    )
    p._origin = {
        "cell_id": "00046016",
        "pos": [0.0, 0.0, 0.0],
        "nearby": [
            {"ref": "FF000001", "name": "Dread Zombie", "hostile": True, "dead": False, "dist": 250.0},
            {"ref": "FF000002", "name": "Dread Zombie", "hostile": True, "dead": False, "dist": 300.0},
        ],
    }
    s.cur = {"cell_id": "00046016", "pos": [0.0, 0.0, 0.0], "hp": 0.0, "dead": True, "nearby": []}

    # First death recorded even with opt.career=None and expedition=None (foes pulled from _origin)
    p.invalidate_planning("death")
    losses = s.opt.career["losses"]
    assert len(losses) == 1
    assert losses[0] == {
        "cell": "00046016",
        "place": "Howling Cave",
        "foes": {"Dread Zombie": 2},
        "level": 21,
        "reason": "dead",
    }

    # Repeated invalidation without reload does not double-count
    p.invalidate_planning("death")
    assert len(s.opt.career["losses"]) == 1

    # Reload resets _death_noted so a second death is recorded too
    p.invalidate_planning("reload")
    p.invalidate_planning("death")
    assert len(s.opt.career["losses"]) == 2

    # Shared helper semantics for afoot._beaten (max_above=0, same_region=True) vs verify_leave (max_above=1)
    assert commitment.deaths_at(s, cells=["00046017"], level=21, max_above=0, same_region=True)
    assert commitment.deaths_at(s, cells=["00046017"], level=22, max_above=0, same_region=True) == []
    assert commitment.deaths_at(s, cells=["00046017"], level=22, max_above=1, same_region=True)
    assert commitment.deaths_at(s, cells=["00046017"], level=23, max_above=1, same_region=True) == []

    # Bare session without `opt` stores fallback losses inside `UiMemory.unsaved` (no private attr)
    bare = SimpleNamespace(cur={"cell_id": "00046016"}, saved_stats={"level": 10})
    commitment.record_death(bare)
    assert len(commitment.career_losses(bare)) == 1
    assert "_career_losses" not in bare.__dict__


def _mk_allies_fixture(flying, monkeypatch, done_stages: set[int]):
    """Build a minimal branching quest fixture for Skingrad, Council Chambers, Guild, and Kvatch."""
    from vibqa.play import quest_log, quest_targets
    from vibqa.play.state import QuestProgressView

    quest_fid = 0x0001E72D
    bravil_entry = (
        "I closed the Oblivion Gate outside of Bravil. I should speak to the Count about sending aid."
    )
    skingrad_entry = "I spoke to the Count of Skingrad. He promised to send soldiers."
    council_entry = "I spoke to Chancellor Ocato. He was unable to promise troops."

    # Stage 23 settles Hassildor (0x0002EC35), stage 32 settles Ocato (0x0001469A).
    hassildor_ref = 0x0002EC35
    ocato_ref = 0x0001469A
    savlian_ref = 0x00028A7A

    skingrad_site = frozenset({(False, 0x00001BCA), (False, 0x00027D59), (False, 0x0002A0CF)})
    council_site = frozenset({(False, 0x00014684)})
    guild_site = frozenset({(False, 0x000235DE)})

    def _space(cid):
        c = commitment.norm_cell(cid)
        if c in ("00001BCA", "00027D59", "0002A0CF", "000235DE", "00014684"):
            return (False, int(c, 16))
        if c == "0000DB06":
            return (True, 0x00032B0E)
        if c == "0004D600":
            return (False, 0x0004D600)
        if c == "0002A24B":
            return (False, 0x0002A24B)
        return None

    def _site(cid):
        sp = _space(cid)
        if sp in skingrad_site:
            return skingrad_site
        if sp in council_site:
            return council_site
        if sp in guild_site:
            return guild_site
        return frozenset()

    person_cells = {
        hassildor_ref: (0x0002A0CF, ("Janus Hassildor", "Skingrad")),
        ocato_ref: (0x00014684, ("High Chancellor Ocato", "Imperial City")),
        savlian_ref: (0x0000DB06, ("Savlian Matius", "Kvatch")),
    }
    world = SimpleNamespace(
        site=_site,
        space_of=_space,
        behind_gate=lambda _c: False,
        same_space=lambda a, b: _space(a) is not None and _space(a) == _space(b),
        in_town=lambda _name: None,
        region=lambda cid: "Chorrol" if commitment.norm_cell(cid) == "000235DE" else "",
        place=lambda cid: {
            "00001BCA": "Castle Skingrad Courtyard",
            "00027D59": "Castle Skingrad County Hall",
            "00014684": "Elder Council Chambers",
            "000235DE": "Fighters Guild",
            "0000DB06": "Kvatch",
        }.get(commitment.norm_cell(cid), ""),
        person=lambda ref: person_cells[ref][1] if ref in person_cells else None,
        _person_record=lambda ref: (
            SimpleNamespace(cell=person_cells[ref][0]) if ref in person_cells else None
        ),
    )

    # Compare: STAGE_DONE == 0 means target is still pending until stage is done.
    targets = (
        (hassildor_ref, (quest_targets.Ask(quest_targets.STAGE_DONE, quest_fid, 23, 0, 0.0, 1),)),
        (ocato_ref, (quest_targets.Ask(quest_targets.STAGE_DONE, quest_fid, 32, 0, 0.0, 1),)),
        (savlian_ref, (quest_targets.Ask(quest_targets.STAGE_DONE, quest_fid, 50, 0, 0.0, 1),)),
    )
    q_obj = quest_log.Quest(
        title=ALLIES,
        entries=((10, "Ask rulers."), (23, skingrad_entry), (32, council_entry), (43, bravil_entry)),
        branches=True,
    )

    class _FakeUpdates:
        def __init__(self):
            self.revision = 1
            self.pending: set[str] = set()
            self.live: dict[str, str] = {}
            self.complete = True
            self.quests: dict[int, QuestProgressView] = {}
            self.sync()

        def sync(self):
            self.quests = {
                quest_fid: QuestProgressView(
                    quest=f"{quest_fid:08X}",
                    stage=max(done_stages) if done_stages else 0,
                    completed=False,
                    done_stages=frozenset(done_stages),
                )
            }

        def title(self, fid):
            return ALLIES if fid == quest_fid else ""

    upd = _FakeUpdates()
    s, p = flying(life._Mind())
    s.world = world
    s.quest_catalog = {quest_fid: q_obj}
    s.quest_targets = {quest_fid: targets}
    s.quest_updates = upd
    s.saved_journal = quest_log.SavedJournal(
        entries=((quest_fid, 43, 3),),
        active=quest_fid,
        progress={quest_fid: (frozenset(done_stages), {})},
    )
    events: list[dict] = []
    monkeypatch.setattr(
        p,
        "_emit_commitment",
        lambda ev, turn, **kw: events.append({"event": ev, "turn": turn, **kw}),
    )
    # Current journal remains stuck on stage 43 (Bravil text) even after stage 23/32 complete.
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: {ALLIES: bravil_entry})
    monkeypatch.setattr(pilot.quest_spots, "silent", lambda _s, _t: "")
    monkeypatch.setattr(pilot.quest_spots, "in_here", lambda _s: [])
    monkeypatch.setattr(pilot.quest_things, "rows", lambda _s, _t: [])
    monkeypatch.setattr(pilot.quest_uses, "rows", lambda _s, _t: [])
    monkeypatch.setattr(pilot.afoot, "goes_on_in", lambda _s, _q, _site: None)
    monkeypatch.setattr(
        pilot.afoot,
        "expedition",
        lambda _s, obs, q=None: (
            {"quest": q or ALLIES, "kind": "city_interior", "root_cell": commitment.norm_cell(obs["cell_id"])}
            if world.site(obs.get("cell_id"))
            else None
        ),
    )

    def _set_done(*stages: int):
        done_stages.clear()
        done_stages.update(stages)
        upd.revision += 1
        upd.sync()
        s.saved_journal = quest_log.SavedJournal(
            entries=((quest_fid, 43, 3),),
            active=quest_fid,
            progress={quest_fid: (frozenset(done_stages), {})},
        )

    return s, p, events, bravil_entry, _set_done


def test_ai1126_branching_quest_closes_site_when_local_target_pledges(flying, monkeypatch):
    done = {10, 22, 41, 43}
    s, p, events, bravil_entry, set_done = _mk_allies_fixture(flying, monkeypatch, done)
    s.cur["cell_id"] = "00027D59"
    p.focus = focus.Focus(ALLIES, bravil_entry)

    # While Hassildor is unsettled, Castle Skingrad acquires the expedition.
    p._sync_expedition({}, 10)
    assert p.expedition is not None
    assert p.expedition.id == "allies_for_bruma:00027D59"

    # Once stage 23 is done (even with journal text stuck on Bravil stage 43), Skingrad closes as site_done.
    set_done(10, 22, 23, 41, 43)
    p._sync_expedition({}, 11)
    assert p.expedition is None
    assert any(e["event"] == "close" and e["reason"] == "site_done" for e in events)


def test_ai1126_unrelated_guild_hall_does_not_acquire_expedition_and_council_does(flying, monkeypatch):
    done = {10, 22, 23, 41, 43}
    s, p, events, bravil_entry, set_done = _mk_allies_fixture(flying, monkeypatch, done)
    p.focus = focus.Focus(ALLIES, bravil_entry)

    # Standing in Chorrol Fighters Guild while active targets are only Council Chambers & Kvatch.
    s.cur["cell_id"] = "000235DE"
    p._sync_expedition({}, 1)
    assert p.expedition is None

    # Entering Elder Council Chambers acquires the expedition with live branching milestone.
    s.cur["cell_id"] = "00014684"
    p._sync_expedition({}, 2)
    assert p.expedition is not None
    assert p.expedition.id == "allies_for_bruma:00014684"
    assert p.expedition.milestone.startswith("It points at ")
    assert "High Chancellor Ocato" in p.expedition.milestone

    # Once stage 32 is done, Elder Council Chambers closes as site_done.
    set_done(10, 22, 23, 32, 41, 43)
    p._sync_expedition({}, 3)
    assert p.expedition is None
    assert any(e["event"] == "close" and e["reason"] == "site_done" for e in events)


def test_ai1126_sanitizes_foreign_region_cells_and_closes_invalid_exterior_root(flying, monkeypatch):
    done = {10, 22, 41, 43}
    s, p, events, bravil_entry, _set_done = _mk_allies_fixture(flying, monkeypatch, done)

    # Pre-polluted expedition retains only cells belonging to Castle Skingrad's site.
    s.cur["cell_id"] = "00027D59"
    p.expedition = commitment.Expedition(
        quest=ALLIES,
        entry=bravil_entry,
        kind="dungeon",
        root_cell="00001BCA",
        region_cells=["00001BCA", "0004D600", "0002A24B", "000235DE", "00027D59"],
    )
    commitment.store_session_expedition(s, p.expedition)
    p._sync_expedition({}, 20)
    assert p.expedition is not None
    assert p.expedition.region_cells == ["00001BCA", "00027D59"]

    # Exterior root_cell with empty world.site closes immediately as invalid_site.
    s.cur["cell_id"] = "0000DB06"
    p.expedition = commitment.Expedition(
        quest=ALLIES,
        entry=bravil_entry,
        kind="dungeon",
        root_cell="0000DB06",
    )
    commitment.store_session_expedition(s, p.expedition)
    p._sync_expedition({}, 21)
    assert p.expedition is None
    assert any(e["event"] == "close" and e["reason"] == "invalid_site" for e in events)


def test_ai1127_locked_door_wait_move_parses_lock_note_and_drops_when_absent():
    def _wait_moves(seen: dict):
        return [m for m in M.listed(seen) if m.action.get("type") == "wait_hour"]

    shop = _wait_moves({
        "locked_door": "00012345",
        "target": {
            "ref": "00012345",
            "name": "Door",
            "lock_note": "This shop is shut for the night. It opens at 08:00: wait_hour with until 9 waits.",
        },
    })
    assert [(m.key, m.action) for m in shop] == [("wait_until_9", {"type": "wait_hour", "until": 9})]

    midnight = _wait_moves({
        "locked_door": "00012345",
        "target": {
            "ref": "00012345",
            "name": "Door",
            "lock_note": (
                "Ranarr-Jo is behind it. Do something else, or use wait_hour with until 0, and look."
            ),
        },
    })
    assert [(m.key, m.action) for m in midnight] == [("wait_until_0", {"type": "wait_hour", "until": 0})]

    for no_hour_seen in (
        {"locked_door": "00012345", "target": {"ref": "00012345", "name": "Door"}},
        {
            "locked_door": "00012345",
            "target": {
                "ref": "00012345",
                "name": "Door",
                "lock_note": "They are there at all hours, so waiting does not bring them out.",
            },
        },
        {
            "locked_door": "00012345",
            "target": {"ref": "00012345", "name": "Door", "lock_note": "Hard lock at your Security 25."},
        },
        {"target": {"ref": "00012345", "name": "Door", "lock_note": "Private home."}},
    ):
        assert _wait_moves(no_hour_seen) == []


def test_ai1133_ai1134_fated_wear_skipped_before_attack_and_hints_forwarded(flying, monkeypatch):
    from vibqa.play.quests.fated import Fate

    s, p = flying(life._Mind())
    s.quest_uses = SimpleNamespace(
        fates={
            "00030142": Fate(
                who="Adamus Phillida",
                form="000355B8",
                name="Rose of Sithis",
                arrow=True,
                bare=True,
                hours=((15, 6),),
                quest=0x1234,
            )
        }
    )
    s.apparel = SimpleNamespace(
        weapons={"0x00025231": SimpleNamespace(name="Silver Bow", skill="Marksman", damage=8)}
    )
    s.cur["possessions"] = {
        "items": [{"id": "0x000355B8", "count": 1}, {"id": "0x00025231", "count": 1}]
    }
    monkeypatch.setattr(
        pilot.quest_spots, "open_stages", lambda _s: [(0x1234, "Permanent Retirement", 20)]
    )
    monkeypatch.setattr(pilot.shed, "to_wear", lambda _s, what: (what, False))

    wear_bow = pilot.Step({"type": "wear", "item": "Silver Bow"}, "equip bow")
    wear_arrow = pilot.Step({"type": "wear", "item": "Rose of Sithis"}, "equip arrow")
    atk = pilot.Step({"type": "attack", "ref": "00030143"}, "shoot target")
    p.plan = pilot.Plan("Assassinate.", [wear_bow, wear_arrow, atk], turn=1, journal=p._journal())
    p._settle({})
    assert wear_bow.state == "done"
    assert wear_arrow.state == "done"
    assert atk.state == "open"
    assert any("attack equips the bow and arrow" in line for line in p.since_plan)
    assert any("attack equips it for the shot or blow" in line for line in p.since_plan)

    # Non-fated wear or wear without a following attack is NOT skipped.
    amulet = pilot.Step({"type": "wear", "item": "Dreamworld Amulet"}, "sleep with it")
    p.plan = pilot.Plan("Dream.", [amulet], turn=2, journal=p._journal())
    p._settle({})
    assert amulet.state == "open"

    # Hints from fated attack refusal/miss and recharging power cast reach since_plan.
    for action_kind, step_act, outcome, hint_text in (
        (
            "attack",
            {"type": "attack", "ref": "00030143"},
            "refused",
            "Only while they wear no armor: from 15:00 to 21:00.",
        ),
        (
            "attack",
            {"type": "attack", "ref": "00030143"},
            "missed",
            "Rose of Sithis lies where it flew to: find it with survey and take it with loot.",
        ),
        (
            "cast",
            {"type": "cast", "item": "Pilgrim's Grace"},
            "recharging",
            "Pilgrim's Grace works once a day, and she has used it.",
        ),
    ):
        st = pilot.Step(step_act, "test")
        p._doing = (M.same(step_act), action_kind, st)
        p._ends = []
        p._hear({"last": {"action": action_kind, "result": {"outcome": outcome, "hint": hint_text}}})
        p._judge(10, {})
        assert hint_text in p.since_plan[-1]


# --- 16. AI-1136: Retire obsolete plan steps when the plan's quest completes or moves on ---

def test_ai1136_completed_trial_retires_fallback_listen_steps_in_menu_and_underwater(
    flying, monkeypatch
):
    log = {"Alteration Training": "Stay underwater with Tooth-in-the-Sea for three hours."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    endure1 = pilot.Step({"type": "listen", "endure": True}, "Stay beside him during the trial.")
    endure2 = pilot.Step({"type": "listen", "endure": True}, "Continue if the first interval times out.")
    endure3 = pilot.Step({"type": "listen", "endure": True}, "Keep waiting until the journal confirms.")
    s, p = flying(life._Mind("pick_0", "plan_1"), life._Planner())
    p.plan = pilot.Plan(
        "Complete the underwater trial.",
        [endure1, endure2, endure3],
        quest="Alteration Training",
        turn=790,
        journal=p._journal(),
    )
    p.focus = focus.Focus("Alteration Training", log["Alteration Training"])
    endure1.state = "done"
    # Trial completes and drops out of the active journal; MOVED_ON replan is in flight.
    log.clear()
    done_ev = threading.Event()
    p.planning = SimpleNamespace(done=done_ev, error=None, result=None)
    p._asked = (796, pilot.MOVED_ON, ())
    p._patience = 0.0  # Even without patience, obsolete steps must never be offered.

    # Turn 796: dialogue menu does not offer obsolete plan_1 or feed old strategy to brief().
    menu_seen = {
        "mode": "menu",
        "menu": {
            "kind": "dialogue",
            "options": [{"i": 0, "label": "Goodbye"}],
        },
    }
    menu_rows = p._moves(menu_seen, lambda a: a)
    assert all(r.key != "plan_1" for r in menu_rows)
    assert [x.state for x in p.plan.steps] == ["done", "superseded", "superseded"]
    assert all("not run:" in line and "Alteration Training" in line for line in p.since_plan[-2:])
    brief_text = pilot.brief(menu_seen, "Urzara.", p.plan, [], planned=True)
    assert "THE PLAN: Complete the underwater trial." not in brief_text
    assert "superseded" not in brief_text
    assert "listen endure (done)" in brief_text

    # Turn 797: underwater back in world with MOVED_ON replan pending -> stands by / surfaces,
    # never runs fallback listen endure; even if replan fails (planning=None), no plan_1 returns.
    s.cur = {**s.cur, "mode": 1, "body": {"underwater": True, "swimming": True, "breath": 18.0}}
    world_rows = p._moves({"nearby": []}, lambda a: a)
    assert all(r.action.get("type") != "listen" for r in world_rows)
    assert any(r.key in (pilot.UP, "stand_by") for r in world_rows)
    p.planning = None
    after_fail_rows = p._moves({"nearby": []}, lambda a: a)
    assert all(r.key != "plan_1" and r.action.get("type") != "listen" for r in after_fail_rows)


def test_ai1136_superseded_steps_do_not_cause_catch_up_to_skip_new_plan_steps(flying, monkeypatch):
    log = {"Alteration Training": "Stay underwater for the trial."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    new_reply = {
        "strategy": "Leave the bay and head to Bravil.",
        "quest": "Buying a house in Bravil",
        "steps": [
            {"action": {"type": "cast", "item": "Water Breathing"}, "why": "Renew breathing."},
            {"action": {"type": "fast_travel", "query": "Bravil"}, "why": "Buy a house."},
        ],
    }
    s, p = flying(life._Mind(), life._Planner(new_reply))
    ask_npc = pilot.Step({"type": "ask", "ref": "0003C166"}, "Finish trial.")
    wb = pilot.Step({"type": "cast", "item": "Water Breathing"}, "Old backup.")
    ft = pilot.Step({"type": "fast_travel", "query": "Bravil"}, "Old exit.")
    p.plan = pilot.Plan(
        "Finish Alteration Training.",
        [ask_npc, wb, ft],
        quest="Alteration Training",
        turn=10,
        journal=p._journal(),
    )
    p.focus = focus.Focus("Alteration Training", log["Alteration Training"])
    ask_npc.state = "done"
    log.clear()
    log["Buying a house in Bravil"] = "Speak to the Count."
    p._wish = pilot.MOVED_ON
    p._wake_planner({}, 11)
    assert p.planning.done.wait(5)
    p._retire_obsolete_steps()
    assert [x.state for x in p.plan.steps] == ["done", "superseded", "superseded"]
    # Even if superseded steps were present in _were_open (mid-flight retirement), _catch_up ignores them.
    p._were_open = list(p.plan.steps)
    p._take_plan(12, {})
    assert p.plan.quest == "Buying a house in Bravil"
    assert [x.state for x in p.plan.steps] == ["open", "open"]
    assert [x.action["type"] for x in p.plan.steps] == ["cast", "fast_travel"]


def test_ai1136_unrelated_quest_change_preserves_plan_steps_and_sent_on_great_gate_runs(
    flying, monkeypatch
):
    log = {
        "Alteration Training": "Stay underwater for three hours.",
        "Other Quest": "Stage 10.",
    }
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    endure1 = pilot.Step({"type": "listen", "endure": True}, "Keep holding breath.")
    s, p = flying(life._Mind())
    p.plan = pilot.Plan(
        "Complete trial.",
        [endure1],
        quest="Alteration Training",
        turn=1,
        journal=p._journal(),
    )
    # Unrelated quest moving does NOT retire Alteration Training's open step.
    log["Other Quest"] = "Stage 20."
    rows = p._moves({"nearby": []}, lambda a: a)
    assert endure1.state == "open"
    assert any(r.key == "plan_1" and r.action == {"type": "listen", "endure": True} for r in rows)

    # _sent_on() urgent combat destination is preserved when the plan's own quest moves on.
    log_gate = {"Defense of Bruma": "Protect Martin until the Great Gate opens."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log_gate))
    fight = pilot.Step({"type": "attack", "ref": "FF003684", "style": "tactical"}, "Guard Martin.")
    gate = pilot.Step({"type": "travel", "query": "Great Gate"}, "Enter the Great Gate.")
    p.plan = pilot.Plan(
        "Defend Bruma.",
        [fight, gate],
        quest="Defense of Bruma",
        turn=5,
        journal=p._journal(),
    )
    p._foes = lambda: True
    log_gate["Defense of Bruma"] = "The Great Gate has opened! I must enter it at once."
    gate_rows = p._moves({}, lambda a: a)
    assert gate.state == "open"
    assert any(
        r.key == "plan_1" and r.action == {"type": "travel", "query": "Great Gate", "past_enemies": True}
        for r in gate_rows
    )


def test_ai1136_plan_quest_persists_through_keep_state_and_go_on(tmp_path, monkeypatch):
    log = {"Alteration Training": "Complete the underwater trial."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    monkeypatch.setattr(pilot.errands, "take", lambda _s, _e: None)
    monkeypatch.setattr(pilot.preparation, "active", lambda _g: False)
    sess_a = tmp_path / "sess_a"
    sess_a.mkdir()
    s = life._Session(sess_a, life._Mind())
    s.turn_index = 4
    p = pilot.RtPilot(s)
    p.plan = pilot.Plan(
        "Complete trial.",
        [pilot.Step({"type": "listen", "endure": True}, "Hold breath.")],
        quest="Alteration Training",
        journal=p._journal(),
    )
    p.focus = focus.Focus("Alteration Training", log["Alteration Training"])
    p._keep_state()
    state_file = s.dir / "situation" / pilot.STATE
    row = json.loads(state_file.read_text(encoding="utf-8").splitlines()[-1])
    assert row["plan_quest"] == "Alteration Training"

    sess_b = tmp_path / "sess_b"
    sess_b.mkdir()
    s2 = life._Session(sess_b, life._Mind())
    s2.opt.from_node = "sess_a_t00004"
    p2 = pilot.RtPilot(s2)
    p2._go_on({}, 0)
    assert p2.plan is not None and p2.plan.quest == "Alteration Training"
    # Even if a chore reply clears focus on a moved journal, focus is cleared cleanly.
    log.clear()
    assert p2._strays({"strategy": "Look around.", "steps": []}, pilot.MOVED_ON) is False
    assert p2.focus is None


def test_ai1136_plan_without_quest_label_retires_when_a_step_finished_the_quest(flying, monkeypatch):
    log = {"Alteration Training": "Complete the underwater trial."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    done_step = pilot.Step({"type": "listen", "endure": True}, "First interval.")
    done_step.state = "done"
    extra_step = pilot.Step({"type": "listen", "endure": True}, "Fallback interval.")
    s, p = flying(life._Mind())
    p.plan = pilot.Plan(
        "Hold breath beside the teacher.",
        [done_step, extra_step],
        quest=None,
        journal=p._journal(),
    )
    log.clear()
    rows = p._moves({"nearby": []}, lambda a: a)
    assert extra_step.state == "superseded"
    assert all(r.key != "plan_1" for r in rows)


# --- 17. AI-1083: getaway wording, pointless retreat suppression & hint forwarding ---

def test_ai1083_getaway_wording_and_pointless_retreat_suppression():
    foe = {
        "ref": "0000AAA1",
        "type": "NPC_",
        "name": "Ogre",
        "dist": 200.0,
        "hostile": True,
        "health_pct": 90,
    }
    door = {
        "ref": "0000CCCC",
        "type": "DOOR",
        "name": "Door",
        "leads_to": "Outside",
        "dist": 150.0,
    }
    sit_retreat = {
        "hostiles": [foe],
        "options": [
            {
                "id": "retreat_from_hostile",
                "summary": "Get away from Ogre: out by a door or a run along the paths",
                "action": {"type": "retreat", "ref": foe["ref"]},
            }
        ],
    }

    default_rows = M.listed({"nearby": [foe, door]})
    leave_row = next(r for r in default_rows if r.action["type"] == "retreat")
    assert leave_row.text == "Get away from Ogre: out by a door or a run along the paths"

    # Both blocked and "kept up with you" suppress leave_* and retreat_from_hostile.
    for last in (
        {
            "action": "retreat",
            "result": {
                "outcome": "blocked",
                "hint": "There is no way off: they are at each door and on each path before you. Fight here.",
            },
        },
        {
            "action": "retreat",
            "result": {
                "outcome": "danger",
                "hint": "It kept up with you: running on does not shake it off. Fight it here.",
            },
        },
        {
            "action": "retreat",
            "result": {"outcome": "danger", "retreat_failing": {"retreats_in_this_chase": 2}},
        },
    ):
        rows = M.listed({"nearby": [foe, door], "situation": sit_retreat, "last": last})
        assert all(r.action["type"] != "retreat" for r in rows)
        assert any(r.action["type"] == "attack" for r in rows)
        assert any(r.action["type"] == "go_to" and r.action["ref"] == door["ref"] for r in rows)

    # Dropping pointless retreat before _no_lost_cause preserves attack on unkillable foe with no door.
    unkillable = {**foe, "killable": False}
    no_door_blocked = M.listed(
        {
            "nearby": [unkillable],
            "last": {
                "action": "retreat",
                "result": {"outcome": "blocked", "hint": "There is no way off. Fight here."},
            },
        }
    )
    assert no_door_blocked[0].action["type"] == "attack"
    assert all(r.action["type"] != "retreat" for r in no_door_blocked)
    no_door_kept_up = M.listed(
        {
            "nearby": [unkillable],
            "last": {
                "action": "retreat",
                "result": {"outcome": "danger", "hint": "It kept up with you. Fight here."},
            },
        }
    )
    assert [r.action["type"] for r in no_door_kept_up] == ["attack"]

    # A door crossing with followed_by is NOT treated as a pointless retreat.
    door_chase_last = {
        "action": "retreat",
        "result": {
            "outcome": "danger",
            "followed_by": foe["ref"],
            "hint": "You are through the door, and Dread Zombie alone came after you.",
        },
    }
    assert M.retreat_pointless({"last": door_chase_last}) is False
    chase_rows = M.listed({"nearby": [foe, door], "last": door_chase_last})
    assert any(r.action["type"] == "retreat" for r in chase_rows)


@pytest.mark.parametrize(
    "outcome,hint",
    [
        (
            "blocked",
            "There is no way off: they are at each door and on each path before you. Fight here.",
        ),
        (
            "danger",
            "It kept up with you: running on does not shake it off. Fight it here.",
        ),
    ],
)
def test_ai1083_pilot_persists_no_getaway_across_heal_and_clears_on_change(
    flying, outcome, hint
):
    foe1 = {"ref": "0000FF01", "type": "CREA", "name": "Brown Bear", "dist": 200.0, "hostile": True}
    foe2 = {"ref": "0000FF02", "type": "CREA", "name": "Will-o'-the-Wisp", "dist": 260.0, "hostile": True}
    s, p = flying(life._Mind())
    s.cur = {**s.cur, "cell_id": "0x00004494", "nearby": [foe1, foe2]}

    p._doing = (M.same({"type": "retreat", "ref": foe1["ref"]}), "retreat", None)
    p._ends = []
    p._hear(
        {
            "nearby": [foe1, foe2],
            "last": {"action": "retreat", "result": {"outcome": outcome, "hint": hint}},
        }
    )
    p._judge(10, {"nearby": [foe1, foe2]})
    assert hint in p.since_plan[-1]

    # Intervening heal does not re-enable pointless retreat in the same cell against the same foes.
    after_heal = {
        "nearby": [foe1, foe2],
        "last": {"action": "heal", "result": {"outcome": "done"}},
    }
    rows = p._moves(after_heal, lambda a: a)
    assert all(r.action["type"] != "retreat" for r in rows)
    assert any(r.action["type"] == "attack" for r in rows)

    # Killing one of the pursuing foes clears _no_getaway.
    foe2_dead = {**foe2, "dead": True, "hostile": False}
    s.cur = {**s.cur, "nearby": [foe1, foe2_dead]}
    rows_after_kill = p._moves({"nearby": [foe1, foe2_dead]}, lambda a: a)
    assert any(r.action["type"] == "retreat" for r in rows_after_kill)

    # Re-arm and confirm cell change also clears _no_getaway.
    s.cur = {**s.cur, "cell_id": "0x00004494", "nearby": [foe1, foe2]}
    p._no_getaway = ("00004494", frozenset({"0000FF01", "0000FF02"}))
    s.cur = {**s.cur, "cell_id": "0x00009999", "nearby": [foe1, foe2]}
    rows_after_cell = p._moves({"nearby": [foe1, foe2]}, lambda a: a)
    assert any(r.action["type"] == "retreat" for r in rows_after_cell)


# --- 18. AI-1154: idle wait source & guaranteed replan ---

def test_ai1154_empty_moves_wait_is_idle_and_does_not_stall_progress(flying, monkeypatch):
    import time

    from vibqa.play.progress import Progress

    monkeypatch.setattr(pilot.quest_spots, "waiting", lambda s: [])
    planner = life._Planner(_plan_reply(None, {"type": "survey", "query": "town"}))
    s, p = flying(life._Mind(), planner=planner)
    p.minds.planner = planner
    p.plan = pilot.Plan("done", [], turn=1, journal=p._journal())
    empty = p._moves({}, lambda a: a)
    assert [(m.key, m.source) for m in empty] == [("wait", "idle")]

    p._plan_after = time.monotonic() + 60.0
    progress = Progress()
    for turn in range(2, 8):
        reply, dec = p.consult({}, turn, "", nearby_refs=set())
        assert reply["action"]["type"] == "wait"
        assert dec["from"] == "idle"
        progress.observe({
            "model_turn": turn,
            "frame": turn * 60,
            "action": reply["action"],
            "decision": dec,
            "model_obs": {},
            "model_obs_after": {
                "cell": "TestCell",
                "pos": [0.0, 0.0, 0.0],
                "hp": 100,
                "stop_reason": "done",
                "last": {"action": "wait", "result": {"outcome": "done"}},
            },
        })
        assert progress.stalled is False

    assert p.planning is None
    assert p._idle_wait is True
    p._plan_after = 0.0
    with pytest.raises(pilot.P.Overtaken):
        p.consult({}, 8, "", nearby_refs=set())
    assert p.planning is not None
    assert p.planning.done.wait(3)
    assert p._idle_wait is False


def test_ai1154_fresh_plan_idle_wait_and_menu_wait_wake_planner(flying, monkeypatch):
    monkeypatch.setattr(pilot.quest_spots, "waiting", lambda s: [])
    planner = life._Planner(_plan_reply(None, {"type": "survey", "query": "Chorrol"}))
    s, p = flying(life._Mind(), planner=planner)
    p.minds.planner = planner
    step_action = {"type": "survey", "query": "Bruma"}
    p.plan = pilot.Plan(
        "fresh",
        [pilot.Step(step_action, "look around")],
        turn=10,
        journal=p._journal(),
    )
    key = p._move_key(M.Move("plan_1", "look", step_action, "plan"), {}, p._stage())
    p.quarantine.fail(*key, "blocked")
    p._plan_after = 0.0

    # turn == plan.turn (< AFRESH) with non-empty plan.open still wakes the planner on idle wait.
    p.consult({}, 10, "", nearby_refs=set())
    assert p.planning is not None
    assert p._asked[1] == pilot.NO_MOVE
    assert p._idle_wait is False
    assert p.planning.done.wait(3)

    # _in_doubt checks move.key == "wait" even when a menu dict is present.
    p.planning = None
    p._wish = None
    p._idle_wait = False
    wait_move = M.Move("wait", "Wait", {"type": "wait", "ms": 1000.0}, "idle")
    assert p._in_doubt(
        {"menu": {"kind": "generic", "options": []}}, 11, wait_move, minds.Choice("wait", sure=0.9)
    ) is False
    assert p._wish == pilot.NO_MOVE
    assert p._idle_wait is True


# --- 19. AI-1155: pointless retreat suppresses overland past_enemies & outdoor seam continuity ---

def test_ai1155_pointless_retreat_drops_overland_past_enemies_but_keeps_doors_and_plan():
    foe = {
        "ref": "0000AAA1",
        "type": "CREA",
        "name": "Mountain Lion",
        "dist": 200.0,
        "hostile": True,
        "health_pct": 95,
    }
    door = {
        "ref": "0000CCCC",
        "type": "DOOR",
        "name": "Cave Door",
        "leads_to": "Cave",
        "dist": 180.0,
    }
    survey = [
        {"i": 0, "name": "Lady's Mantle", "destination_area": "exterior"},
        {"i": 1, "name": "Waygate", "type": "DOOR", "leads_to": "Inside"},
    ]
    kept_up = {
        "action": "retreat",
        "result": {
            "outcome": "danger",
            "hint": "It kept up with you: running on does not shake it off. Fight it here.",
        },
    }
    situation = {
        "hostiles": [foe],
        "options": [
            {
                "id": "pull_and_isolate",
                "summary": "Pull one away",
                "action": {"type": "retreat", "ref": foe["ref"]},
            },
            {
                "id": "escape_via_travel",
                "summary": "Break contact along surveyed pathgrid route to Lady's Mantle",
                "action": {"type": "travel", "option": 0, "past_enemies": True},
            },
            {
                "id": "withdraw_via_P1",
                "summary": "Leave through P1",
                "action": {"type": "go_to", "ref": door["ref"], "past_enemies": True},
            },
            {
                "id": "run_to_door_ref",
                "summary": "Sprint to Cave Door",
                "action": {"type": "go_to", "ref": "0000DDDD", "past_enemies": True},
            },
            {
                "id": "run_to_survey_door",
                "summary": "Sprint to Waygate",
                "action": {"type": "travel", "option": 1, "past_enemies": True},
            },
        ],
    }
    extra_door = {"ref": "0000DDDD", "type": "DOOR", "name": "Other Door", "dist": 250.0}
    plan = [("plan_1", "Run to Chorrol", {"type": "travel", "query": "Chorrol", "past_enemies": True})]

    for extra in ({"last": kept_up}, {"no_getaway": True}):
        rows = M.listed(
            {"nearby": [foe, door, extra_door], "survey": survey, "situation": situation, **extra},
            plan=plan,
        )
        keys = {r.key for r in rows}
        assert "pull_and_isolate" not in keys
        assert "leave_Mountain_Lion_0000AAA1" not in keys
        assert "escape_via_travel" not in keys
        assert "plan_1" in keys
        assert "withdraw_via_P1" in keys
        assert "run_to_door_ref" in keys
        assert "run_to_survey_door" in keys
        assert "fight_Mountain_Lion_0000AAA1" in keys


def test_ai1155_no_getaway_persists_across_outdoor_grid_seams_only(flying):
    foe1 = {"ref": "0000FF01", "type": "CREA", "name": "Mountain Lion", "dist": 200.0, "hostile": True}
    foe2 = {"ref": "0000FF02", "type": "CREA", "name": "Clannfear", "dist": 260.0, "hostile": True}
    s, p = flying(life._Mind())
    s.world = SimpleNamespace(
        same_space=lambda a, b: {a, b} == {"00004494", "00004495"},
    )
    p._no_getaway = ("00004494", frozenset({"0000FF01", "0000FF02"}))

    # Outdoor grid seam in the same exterior worldspace keeps _no_getaway active.
    s.cur = {**s.cur, "cell_id": "0x00004495", "cflags": 0, "nearby": [foe1, foe2]}
    assert p._getaway_spent({"nearby": [foe1, foe2]}) is True

    # Missing cflags fails closed on cell change instead of assuming exterior.
    s.cur = {k: v for k, v in s.cur.items() if k != "cflags"}
    assert p._getaway_spent({"nearby": [foe1, foe2]}) is False

    # Interior cell change clears _no_getaway even if same_space would say True.
    p._no_getaway = ("00004494", frozenset({"0000FF01", "0000FF02"}))
    s.cur = {**s.cur, "cell_id": "0x00004495", "cflags": 1, "nearby": [foe1, foe2]}
    assert p._getaway_spent({"nearby": [foe1, foe2]}) is False

    # Re-arm and confirm different exterior worldspace clears _no_getaway.
    p._no_getaway = ("00004494", frozenset({"0000FF01", "0000FF02"}))
    s.cur = {**s.cur, "cell_id": "0x00009999", "cflags": 0, "nearby": [foe1, foe2]}
    assert p._getaway_spent({"nearby": [foe1, foe2]}) is False

    # Re-arm and confirm losing a pursuer clears _no_getaway across the seam.
    p._no_getaway = ("00004494", frozenset({"0000FF01", "0000FF02"}))
    s.cur = {**s.cur, "cell_id": "0x00004495", "cflags": 0, "nearby": [foe1]}
    assert p._getaway_spent({"nearby": [foe1]}) is False


# --- 20. AI-1156, AI-1157, and AI-1155 follow-up (evil_061 t49) ---

def test_ai1156_bruma_great_gate_notice_waits_with_game_held_and_enters_gate(flying, monkeypatch):
    import time

    log = {"Defense of Bruma": "Martin and I have arrived on the battlefield."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    gate_reply = _plan_reply(
        "Great Gate",
        {"type": "travel", "query": "0002756E", "past_enemies": True},
    )
    planner = life._Planner(gate_reply)
    orig_plan = planner.plan

    def slow_plan(*args):
        time.sleep(0.08)
        return orig_plan(*args)

    planner.plan = slow_plan
    s, p = flying(life._Mind("plan_1"), planner)
    monkeypatch.setattr(p, "_foes", lambda: True)
    held: list[bool] = []
    s.stand_still = lambda *, paused=False: held.append(paused)
    executed: list[tuple[dict, dict]] = []
    s.execute = lambda action, **kw: executed.append((action, kw))

    p.plan = pilot.Plan(
        "Hold the line beside Martin.",
        [pilot.Step({"type": "attack", "ref": "FF005224"}, "guard Martin")],
        quest="Defense of Bruma",
        turn=10,
        journal=p._journal(),
    )
    p._patience = 0.0
    p._plan_after = 0.0
    # Simulate post-notice state from 040 t12 / 041 t17 / neutral_103 t210.
    log["Great Gate"] = "The Great Gate has opened! I must enter it at once."
    foes = [
        {"ref": f"FF00522{i}", "type": "CREA", "name": "Storm Atronach", "dist": 140.0 + i, "hostile": True}
        for i in range(7)
    ]
    martin = {"ref": "0001E745", "type": "NPC_", "name": "Brother Martin", "dist": 162.0, "health_pct": 92}
    seen = {
        "hp": 252.4,
        "max_hp": 437.0,
        "just_read": ["The Great Gate has opened! I must enter it at once."],
        "nearby": [*foes, martin],
        "situation": {
            "hostiles": foes,
            "options": [{
                "id": "survey_road_escape",
                "summary": "Survey mapped pathgrid road toward town to break contact safely",
                "action": {"type": "survey", "query": "path to Bruma"},
            }],
        },
    }
    reply, _ = p.consult(seen, 17, "", nearby_refs={r["ref"] for r in seen["nearby"]})
    assert held == []
    assert len(executed) >= 1
    assert all(kw.get("phase") == "think" and not kw.get("hold") for _, kw in executed)
    assert reply["action"] == {"type": "travel", "query": "0002756E", "past_enemies": True}


def test_ai1157_lock_with_in_sight_note_is_offered_to_lawful_character():
    from vibqa.play import locks

    base_target = {
        "ref": "000517D2",
        "name": "Castle Bruma Dungeon",
        "lock_prompt": True,
        "crime_warning": True,
    }
    sit = {
        "hostiles": [],
        "options": [{
            "id": "activate_target",
            "summary": "Open door",
            "action": {"type": "activate"},
        }],
    }
    in_sight_rows = M.listed({
        "target": {**base_target, "lock_note": f"{locks.IN_SIGHT}: the quest wants you caught."},
        "situation": sit,
    })
    pick = next(r for r in in_sight_rows if r.key == "activate_target")
    assert pick.text.startswith("Pick the lock of Castle Bruma Dungeon")
    assert locks.IN_SIGHT in pick.text

    unseen_rows = M.listed({
        "target": {**base_target, "lock_note": f"{locks.UNSEEN}: nobody is watching."},
        "situation": sit,
    })
    assert any(r.key == "activate_target" for r in unseen_rows)

    blocked_rows = M.listed({
        "target": {**base_target, "lock_note": "To pick this lock is a crime. Look for its key."},
        "situation": sit,
    })
    assert all(r.key != "activate_target" for r in blocked_rows)


def test_ai1155_full_health_open_field_1v1_does_not_inject_unpriced_leave():
    lion = {
        "ref": "FF004B7E",
        "type": "CREA",
        "name": "Mountain Lion",
        "dist": 1077.0,
        "hostile": True,
        "health_pct": 100,
    }
    engage = {
        "id": "engage_tactical",
        "summary": "Tactical on Mountain Lion",
        "action": {"type": "attack", "ref": lion["ref"], "style": "tactical"},
    }
    evade = {
        "id": "funnel_to_P1",
        "summary": "Move to P1",
        "action": {"type": "evade", "option": 0},
    }
    survey_escape = {
        "id": "survey_road_escape",
        "summary": "Survey road to town",
        "action": {"type": "survey", "query": "path to Bruma"},
    }
    door = {"ref": "0000CCCC", "type": "DOOR", "name": "Cave Door", "dist": 250.0, "leads_to": "Cave"}
    sit_one = {"hostiles": [lion], "options": [engage, evade, survey_escape]}

    # Above half health (100% and 79%) against 1 killable fast melee foe: suppress evade, retreat, door runs.
    for hp in (289.0, 228.5):
        rows = M.listed({"hp": hp, "max_hp": 289.0, "nearby": [lion, door], "situation": sit_one})
        keys = {r.key for r in rows}
        assert "engage_tactical" in keys
        assert all(not k.startswith(("leave_", "funnel_", "door_", "withdraw_via_")) for k in keys)
        assert "survey_road_escape" not in keys

    # Below half health (41.5%): leave_* and reachable door run (with speed-adjusted cost) stay available.
    low_rows = M.listed({"hp": 120.0, "max_hp": 289.0, "nearby": [lion, door], "situation": sit_one})
    assert any(r.key.startswith("leave_") for r in low_rows)
    low_door = next(r for r in low_rows if r.key.startswith("door_"))
    assert "health on the run" not in low_door.text  # lion is 1077u away, catches after door reached

    # Exemptions at full health: 2+ hostiles, ranged caster, slow Mudcrab, unwinnable/immune, missing vitals.
    wolf = {"ref": "FF004B99", "type": "CREA", "name": "Timber Wolf", "dist": 900.0, "hostile": True}
    assert any(
        r.key.startswith("leave_")
        for r in M.listed({
            "hp": 289.0,
            "max_hp": 289.0,
            "nearby": [lion, wolf],
            "situation": {"hostiles": [lion, wolf], "options": [engage]},
        })
    )
    mage = {
        "ref": "FF004C00",
        "type": "NPC_",
        "name": "Bandit Mage",
        "dist": 500.0,
        "hostile": True,
        "threat": {"ranged": True, "move_speed": 210.0},
    }
    assert any(
        r.key.startswith("leave_")
        for r in M.listed({
            "hp": 289.0,
            "max_hp": 289.0,
            "nearby": [mage],
            "situation": {"hostiles": [mage], "options": [engage]},
        })
    )
    crab = {"ref": "FF004C01", "type": "CREA", "name": "Mudcrab", "dist": 300.0, "hostile": True}
    assert any(
        r.key.startswith("leave_")
        for r in M.listed({
            "hp": 289.0,
            "max_hp": 289.0,
            "nearby": [crab],
            "situation": {"hostiles": [crab], "options": [engage]},
        })
    )
    for flag in ({"outlook": "kills you in 5 seconds"}, {"killable": False}):
        flagged = {**lion, **flag}
        assert any(
            r.key.startswith("leave_")
            for r in M.listed({
                "hp": 289.0,
                "max_hp": 289.0,
                "nearby": [flagged],
                "situation": {"hostiles": [flagged], "options": [engage]},
            })
        )
    assert any(
        r.key.startswith("leave_")
        for r in M.listed({
            "hp": 289.0,
            "max_hp": 289.0,
            "nearby": [lion],
            "situation": {
                "hostiles": [lion],
                "fight": {"foes": [{"ref": lion["ref"], "immune": True}]},
                "options": [engage],
            },
        })
    )
    assert any(r.key.startswith("leave_") for r in M.listed({"nearby": [lion]}))


def test_ai1155_evil065_clannfear_sequence_blocks_evade_retreat_and_lethal_door_runs():
    base_foe = {
        "ref": "FF004CF3",
        "type": "CREA",
        "name": "Clannfear",
        "hostile": True,
        "health_pct": 100,
    }
    threat = {
        "archetype": "fast_charger",
        "expected_dps": 10.11,
        "reach": 140.0,
        "move_speed": 290.0,
        "ranged": False,
    }
    engage_tac = {
        "id": "engage_tactical",
        "summary": "Tactical on Clannfear",
        "action": {"type": "attack", "ref": base_foe["ref"], "style": "tactical"},
    }
    engage_grd = {
        "id": "engage_guarded",
        "summary": "Guarded on Clannfear",
        "action": {"type": "attack", "ref": base_foe["ref"], "style": "guarded"},
    }
    funnel1 = {"id": "funnel_to_P1", "summary": "Move to P1", "action": {"type": "evade", "option": 0}}
    funnel2 = {"id": "funnel_to_P2", "summary": "Move to P2", "action": {"type": "evade", "option": 1}}
    far_door = {
        "ref": "00034E32",
        "type": "DOOR",
        "name": "Wood Door to Blackwood",
        "leads_to": "Tamriel",
        "dist": 1935.0,
    }
    near_door = {
        "ref": "00034E33",
        "type": "DOOR",
        "name": "Close Door",
        "leads_to": "Tamriel",
        "dist": 250.0,
    }

    # t13: 289/289 HP, Clannfear 947u away -> drop funnel_to_P1/P2 and leave_*.
    f13 = {**base_foe, "dist": 947.0, "threat": {**threat, "expected_dps": 5.19}}
    rows13 = M.listed({
        "hp": 289.0,
        "max_hp": 289.0,
        "nearby": [f13],
        "situation": {"hostiles": [f13], "options": [engage_tac, engage_grd, funnel1, funnel2]},
    })
    assert {r.key for r in rows13} == {"engage_tactical", "engage_guarded"}

    # t14: 228.5/289 HP (79%), Clannfear 107u away -> drop leave_*.
    f14 = {**base_foe, "dist": 107.0, "threat": {**threat, "expected_dps": 7.49}}
    rows14 = M.listed({
        "hp": 228.5,
        "max_hp": 289.0,
        "nearby": [f14],
        "situation": {"hostiles": [f14], "options": [engage_tac, engage_grd]},
    })
    assert all(not r.key.startswith("leave_") for r in rows14)

    # t15: 95.5/289 HP (33%), Clannfear 106u dps=10.11 -> drop lethal 1935u door, price reachable 250u door.
    f15 = {**base_foe, "dist": 106.0, "threat": threat}
    rows15 = M.listed({
        "hp": 95.5,
        "max_hp": 289.0,
        "nearby": [f15, far_door, near_door],
        "situation": {"hostiles": [f15], "options": [engage_tac, engage_grd]},
        "last": {
            "action": "retreat",
            "result": {"outcome": "danger", "hint": "It kept up with you: running on does not shake it off."},
        },
    })
    keys15 = {r.key for r in rows15}
    assert "door_Wood_Door_to_Blackwood_00034E32" not in keys15
    kept_door = next(r for r in rows15 if r.key == "door_Close_Door_00034E33")
    assert "(costs about 14 health on the run)" in kept_door.text
    assert kept_door.action == {"type": "go_to", "ref": "00034E33", "past_enemies": True}

    # t17: 35.3/289 HP (12%), no_getaway=True -> drop evade (funnel_to_*) AND lethal 1869u door.
    f17 = {**base_foe, "dist": 283.0, "threat": threat}
    rows17 = M.listed({
        "hp": 35.3,
        "max_hp": 289.0,
        "no_getaway": True,
        "nearby": [f17, {**far_door, "dist": 1869.0}],
        "situation": {"hostiles": [f17], "options": [engage_tac, engage_grd, funnel1, funnel2]},
    })
    keys17 = {r.key for r in rows17}
    assert "funnel_to_P1" not in keys17
    assert "funnel_to_P2" not in keys17
    assert "door_Wood_Door_to_Blackwood_00034E32" not in keys17

    # t19: 23.7/289 HP (8%), Clannfear 215u away, 1799u door -> lethal door run dropped, attacks kept.
    f19 = {**base_foe, "dist": 215.0, "threat": threat}
    rows19 = M.listed({
        "hp": 23.7,
        "max_hp": 289.0,
        "nearby": [f19, {**far_door, "dist": 1799.0}],
        "situation": {"hostiles": [f19], "options": [engage_tac, engage_grd]},
    })
    keys19 = {r.key for r in rows19}
    assert "door_Wood_Door_to_Blackwood_00034E32" not in keys19
    assert "engage_tactical" in keys19 and "engage_guarded" in keys19


def test_ai1249_gatekeeper_survey_door_run_sets_past_enemies_and_preserves_stands_for():
    gatekeeper = {
        "ref": "000435B7",
        "type": "CREA",
        "name": "Gatekeeper",
        "dist": 666.0,
        "hostile": True,
        "killable": False,
        "outlook": "heals 18 health a second",
    }
    survey_row = {
        "i": 0,
        "name": "Jayred Ice-Veins",
        "type": "SPAWN",
        "estimated_walk": 12534,
        "walk_after_gate": 33,
        "doors": 1,
        "leads_to": "The Wastrel's Purse",
        "place": "The Wastrel's Purse",
        "dist": 9260,
    }
    rows = M.listed({
        "hp": 371.9,
        "max_hp": 387.0,
        "nearby": [gatekeeper],
        "survey_query": "Jayred Ice-Veins",
        "survey": [survey_row],
    })
    found_0 = next(r for r in rows if r.key == "found_0")
    assert "(costs about " in found_0.text and "health on the run)" in found_0.text
    assert found_0.action == {"type": "travel", "option": 0, "past_enemies": True}

    plan_step = pilot.Step({"type": "travel", "query": "Jayred Ice-Veins"}, "Recruit Jayred")
    fake_pilot = SimpleNamespace(_stands_for={M.same({"type": "travel", "option": 0}): plan_step})
    assert pilot.RtPilot._stood_for(fake_pilot, found_0) is plan_step


def test_ai1249_at_your_heels_and_disallowed_actions_do_not_claim_on_the_run():
    wolf = {
        "ref": "FF001122",
        "type": "CREA",
        "name": "Timber Wolf",
        "dist": 100.0,
        "hostile": True,
        "threat": {"move_speed": 290.0, "reach": 140.0, "expected_dps": 8.0, "ranged": False},
    }
    door = {"ref": "000120AB", "type": "DOOR", "name": "Cave Door", "dist": 250.0, "leads_to": "Cave"}
    survey_door = {
        "i": 0,
        "name": "Cave Door",
        "type": "DOOR",
        "dist": 250.0,
        "leads_to": "Cave",
    }
    base_seen = {
        "hp": 120.0,
        "max_hp": 300.0,
        "nearby": [wolf, door],
        "situation": {"hostiles": [wolf]},
        "survey_query": "Cave Door",
        "survey": [survey_door],
    }

    heels_rows = M.listed({**base_seen, "at_your_heels": "Timber Wolf"})
    heels_travel = next(r for r in heels_rows if r.key == "found_0")
    heels_door = next(r for r in heels_rows if r.key == "door_Cave_Door_000120AB")
    assert "on the run" not in heels_travel.text
    assert "past_enemies" not in heels_travel.action
    assert "on the run" in heels_door.text
    assert heels_door.action == {"type": "go_to", "ref": "000120AB", "past_enemies": True}

    blocked_run_rows = M.listed(base_seen, allowed=lambda a: None if a.get("past_enemies") else a)
    for key in ("found_0", "door_Cave_Door_000120AB"):
        move = next(r for r in blocked_run_rows if r.key == key)
        assert "on the run" not in move.text
        assert "past_enemies" not in move.action


def test_ai1249_vahtacen_multi_door_survey_subtracts_walk_after_gate_and_drops_lethal_without_fight():
    survey_row = {
        "i": 0,
        "name": "Frostcrag Spire",
        "type": "SPOT",
        "estimated_walk": 167509,
        "walk_after_gate": 158305,
        "doors": 2,
        "leads_to": "Vahtacen",
        "dist": 5910,
    }
    wraith_a = {
        "ref": "FF0071B5",
        "type": "CREA",
        "name": "Gloom Wraith",
        "dist": 666.0,
        "hostile": True,
        "threat": {"move_speed": 235.0, "reach": 145.0, "expected_dps": 40.0, "ranged": False},
    }
    wraith_b = {**wraith_a, "ref": "FF0071B6", "dist": 667.0}
    seen = {
        "hp": 563.0,
        "max_hp": 563.0,
        "nearby": [wraith_a, wraith_b],
        "situation": {"hostiles": [wraith_a, wraith_b]},
        "survey_query": "Frostcrag Spire",
        "survey": [survey_row],
        "pathgrid": {"on_pathgrid": False},
    }
    probe = M.Move("found_0", "", {"type": "travel", "option": 0}, "survey")
    assert M._door_dist(probe, seen) == 9204.0

    # Even with all fights blocked and no heal/drink option, lethal door run is dropped.
    def block_fights(m: M.Move) -> bool:
        return m.action["type"] in ("attack", "retreat")
    rows = M.listed(seen, blocked=block_fights)
    assert all(r.key != "found_0" for r in rows)
    assert any(r.key == "back_on_path" for r in rows)

    # Without any other legal move, M.available falls back to wait instead of reviving the lethal run.
    solo_seen = {k: v for k, v in seen.items() if k != "pathgrid"}
    solo_rows = M.listed(solo_seen, blocked=block_fights)
    assert all(r.key != "found_0" for r in solo_rows)
    assert [r.key for r in M.available(solo_rows, block_fights)] == ["wait"]


def test_ai1156_stand_still_filling_active_quest_from_none_does_not_drop_plan(flying, monkeypatch):
    import time

    log = {"Defense of Bruma": "Martin and I have arrived on the battlefield."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    gate_reply = _plan_reply(
        "Great Gate",
        {"type": "travel", "query": "0002756E", "past_enemies": True},
    )
    planner = life._Planner(gate_reply, gate_reply)
    orig_plan = planner.plan

    def slow_plan(*args):
        time.sleep(0.08)
        return orig_plan(*args)

    planner.plan = slow_plan
    s, p = flying(life._Mind("plan_1"), planner)
    monkeypatch.setattr(p, "_foes", lambda: True)
    s.cur = {
        **s.cur,
        "active_quest": None,
        "active_quest_stage": None,
        "active_quests": [
            {"id": "0x0001E72F", "stage": 47, "completed": False},
            {"id": "0x0001E730", "stage": 10, "completed": False},
        ],
    }
    stage_before = p._stage()

    held: list[bool] = []
    s.stand_still = lambda *, paused=False: held.append(paused)

    def fill_active_quest():
        s.cur = {**s.cur, "active_quest": "0x0001E730", "active_quest_stage": 10}

    s.on_think = fill_active_quest
    p.plan = pilot.Plan(
        "Hold the line beside Martin.",
        [pilot.Step({"type": "attack", "ref": "FF007250"}, "guard Martin")],
        quest="Defense of Bruma",
        turn=71,
        journal=p._journal(),
    )
    p._plan_stage = stage_before
    p._plan_after = 0.0
    log["Great Gate"] = "The Great Gate has opened! I must enter it at once."
    foe = {"ref": "FF007250", "type": "NPC_", "name": "Dremora Kynmarcher", "dist": 180.0, "hostile": True}
    reply, _ = p.consult(
        {"hp": 380.0, "max_hp": 437.0, "nearby": [foe]},
        72,
        "",
        nearby_refs={foe["ref"]},
    )
    assert held == []
    assert len(s.held) >= 1 and all(phase == "think" and not h for phase, h, _ in s.held)
    assert p._stage() != stage_before  # log moved on before live think slice
    filled_stage = p._stage()
    s.cur = {**s.cur, "active_quest": None, "active_quest_stage": None}
    assert p._stage() == filled_stage
    assert p.planner.epoch == 1  # initial journal move only; live active_quest fill did not invalidate
    assert planner.asked.count(pilot.MOVED_ON) == 1
    assert reply["action"] == {"type": "travel", "query": "0002756E", "past_enemies": True}


def test_ai1156_await_news_rewakes_within_budget_when_real_stage_moves_on_hold(flying, monkeypatch):
    import time

    log = {"Defense of Bruma": "Protect Martin."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    first_reply = _plan_reply("Great Gate", {"type": "travel", "query": "first_stale"})
    second_reply = _plan_reply("Great Gate", {"type": "travel", "query": "0002756E", "past_enemies": True})
    planner = life._Planner(first_reply, second_reply, second_reply)
    orig_plan = planner.plan

    def slow_plan(*args):
        time.sleep(0.06)
        return orig_plan(*args)

    planner.plan = slow_plan
    s, p = flying(life._Mind("plan_1"), planner)
    monkeypatch.setattr(p, "_foes", lambda: True)
    s.cur = {**s.cur, "active_quests": [{"id": "0x0001E730", "stage": 10, "completed": False}]}
    p.plan = pilot.Plan(
        "Old plan.",
        [pilot.Step({"type": "attack", "ref": "FF007250"}, "guard Martin")],
        quest="Defense of Bruma",
        turn=71,
        journal=p._journal(),
    )
    p._plan_stage = p._stage()
    p._plan_after = 0.0
    log["Great Gate"] = "The Great Gate has opened!"

    held: list[bool] = []
    s.stand_still = lambda *, paused=False: held.append(paused)
    mutated = [False]

    def move_stage_once():
        if not mutated[0]:
            mutated[0] = True
            s.cur = {**s.cur, "active_quests": [{"id": "0x0001E730", "stage": 20, "completed": False}]}
            log["Great Gate"] = "Enter the Great Gate at once!"

    s.on_think = move_stage_once
    foe = {"ref": "FF007250", "type": "NPC_", "name": "Dremora Kynmarcher", "dist": 180.0, "hostile": True}
    reply, _ = p.consult(
        {"hp": 380.0, "max_hp": 437.0, "nearby": [foe]},
        72,
        "",
        nearby_refs={foe["ref"]},
    )
    assert held == []
    assert len(s.held) >= 1 and all(phase == "think" and not h for phase, h, _ in s.held)
    assert p.planner.epoch == 2  # invalidated before wait and again on real stage change during live think
    assert planner.asked.count(pilot.MOVED_ON) == 2
    assert reply["action"] == {"type": "travel", "query": "0002756E", "past_enemies": True}


# --- Basis-gated quest resting, stale focus clearing, and fresh-leads-first steering (AI-1163) ---


def test_quest_rest_disposition_stays_held_across_24h_and_high_gold_until_speech_or_charm_changes(
    flying, monkeypatch
):
    info_q = "Information Gathering"
    other_q = "Independent Thievery"
    log = {
        info_q: "I must find out who leads the Blackwood Company.",
        other_q: "Sell 50 gold worth of stolen goods to Ongar.",
    }
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    monkeypatch.setattr(pilot.quest_spots, "silent", lambda _s, _q: None)
    monkeypatch.setattr(pilot.quest_news, "stuck", lambda _s, _q: False)
    monkeypatch.setattr(pilot.revisits, "holds_back", lambda _s, _q: False)
    refused = {"on": True}
    from vibqa.play import liking, talk

    monkeypatch.setattr(
        liking,
        "refused",
        lambda _s, q: "Ajum-Kajin tells of 'Blackwood' only from disposition 90." if (
            q == info_q and refused["on"]
        ) else "",
    )
    monkeypatch.setattr(
        talk,
        "leads",
        lambda _s: [
            {"title": "Canvas the Castle", "area": "Chorrol", "line": "Side",
             "start": "Ask Countess Valga about the painting."}
        ],
    )
    planner = life._Planner(
        _plan_reply(info_q, {"type": "ask", "query": "Ajum-Kajin"}),
        _plan_reply(
            other_q,
            {"type": "travel", "query": "Ongar"},
            leaves={"reason": "compass", "about": "Ajum-Kajin wants disposition 90"},
        ),
        _plan_reply(info_q, {"type": "travel", "query": "Ajum-Kajin"}),
        _plan_reply(info_q, {"type": "travel", "query": "Ajum-Kajin"}),
        _plan_reply(info_q, {"type": "travel", "query": "Ajum-Kajin"}),
        _plan_reply(info_q, {"type": "travel", "query": "Ajum-Kajin"}),
    )
    s, p = flying(life._Mind("plan_1"), planner)
    s._stash = {"containers": {}, "hours": 10.0}
    s.saved_stats = {
        "level": 18,
        "skills": {"Speechcraft": 30, "Illusion": 20, "Security": 20, "Alteration": 20},
        "attributes": {"Personality": 40},
    }
    s.cur = {
        **s.cur,
        "game_hour": 14.0,
        "possessions": {
            "items_complete": True,
            "items": [{"id": "0x0000000F", "count": 11880, "ft": 35, "name": "Gold"}],
        },
    }
    _run_planner_cycle(p, 0)
    assert p.focus is not None and p.focus.quest == info_q

    # Switch away after disposition refusal -> Information Gathering enters quests_on_hold.
    p.lately.append(("ask Ajum-Kajin", ActionResult.from_legacy("ask", {"outcome": "refused"})))
    _run_planner_cycle(p, 10, wish=pilot.LAST_STEP)
    rested = commitment.active_rested_quests(s, s.cur, journal=log)
    assert info_q.casefold() in rested
    assert rested[info_q.casefold()].kind == "disposition"

    # +48 game hours and +1,689 gold above bribe ceiling must NOT wake it.
    s._stash["hours"] = 58.0
    s.cur = {
        **s.cur,
        "game_hour": 14.0,
        "possessions": {
            "items_complete": True,
            "items": [{"id": "0x0000000F", "count": 13569, "ft": 35, "name": "Gold"}],
        },
    }
    _run_planner_cycle(p, 20, wish=pilot.LAST_STEP)
    assert p.plan.quest == other_q
    assert "quests_on_hold" in planner.told[-1]
    assert info_q in planner.told[-1]["quests_on_hold"]
    assert planner.told[-1]["fresh_leads_first"][0]["title"] == "Canvas the Castle"
    assert "rested_quest_refused" in [
        json.loads(line).get("event")
        for line in (s.dir / "situation" / "plans.jsonl").read_text(encoding="utf-8").splitlines()
    ]

    # Raising Speechcraft immediately wakes Information Gathering and accepts the plan.
    s.saved_stats["skills"]["Speechcraft"] = 31
    log[other_q] = "Sold 50 gold of stolen goods to Ongar."
    _run_planner_cycle(p, 30, wish=pilot.MOVED_ON)
    assert info_q.casefold() not in commitment.active_rested_quests(s, s.cur, journal=log)
    assert p.plan.quest == info_q

    # Re-rest via Personality / Charm check as well.
    commitment.rest_quest(
        s, info_q, entry=log[info_q],
        leaves_spec={"reason": "compass", "about": "wants 90"}, turn=35, obs=s.cur
    )
    s.saved_stats["attributes"]["Personality"] = 45
    assert info_q.casefold() not in commitment.active_rested_quests(s, s.cur, journal=log)

    commitment.rest_quest(
        s, info_q, entry=log[info_q],
        leaves_spec={"reason": "compass", "about": "wants 90"}, turn=36, obs=s.cur
    )
    from vibqa.play import care

    monkeypatch.setattr(care, "_known_charm", lambda *a, **k: {"name": "Beguile", "magnitude": 40})
    assert info_q.casefold() not in commitment.active_rested_quests(s, s.cur, journal=log)


def test_leaving_shop_for_dungeon_on_same_quest_with_needs_thing_does_not_rest_active_quest(
    flying, monkeypatch
):
    hammer = "The Antipodean Hammer"
    other = "Independent Thievery"
    log = {
        hammer: "Bring Cutter Madness Ore and a Matrix.",
        other: "Sell stolen goods to Ongar.",
    }
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    monkeypatch.setattr(pilot.quest_spots, "silent", lambda _s, _q: None)
    monkeypatch.setattr(pilot.quest_news, "stuck", lambda _s, _q: False)
    monkeypatch.setattr(pilot.revisits, "holds_back", lambda _s, _q: False)
    from vibqa.play import belongings

    carried = {"ore": 0}
    monkeypatch.setattr(
        belongings,
        "lacks",
        lambda _s, item: item.casefold() == "madness ore" and carried["ore"] == 0,
    )
    planner = life._Planner(
        _plan_reply(
            hammer,
            {"type": "travel", "query": "Xirethard, Subterrane"},
            leaves={"reason": "needs_thing", "about": "Madness Ore"},
        ),
        _plan_reply(
            other,
            {"type": "travel", "query": "Ongar"},
            leaves={"reason": "needs_thing", "about": "Madness Ore"},
        ),
        _plan_reply(hammer, {"type": "ask", "query": "Cutter"}),
        _plan_reply(hammer, {"type": "ask", "query": "Cutter"}),
    )
    s, p = flying(life._Mind("plan_1"), planner)
    s._stash = {"containers": {}, "hours": 5.0}
    s.cur = {**s.cur, "cell_id": "0x0001231F", "possessions": {"items_complete": True, "items": []}}
    p.focus = focus.Focus(hammer, log[hammer])
    p.expedition = commitment.Expedition(
        quest=hammer, entry=log[hammer], kind="dungeon", root_cell="0001231F"
    )

    # Leaving Cutter's Weapons for Xirethard on the SAME quest must NOT rest The Antipodean Hammer.
    _run_planner_cycle(p, 5)
    assert p.plan.quest == hammer
    assert hammer.casefold() not in commitment.active_rested_quests(s, s.cur, journal=log)

    # Switching away to another quest while still lacking Madness Ore rests it across +48h.
    p.focus = focus.Focus(hammer, log[hammer])
    p.expedition = commitment.Expedition(
        quest=hammer, entry=log[hammer], kind="dungeon", root_cell="00010369"
    )
    _run_planner_cycle(p, 15, wish=pilot.LAST_STEP)
    assert p.plan.quest == other
    assert hammer.casefold() in commitment.active_rested_quests(s, s.cur, journal=log)

    s._stash["hours"] = 53.0
    _run_planner_cycle(p, 25, wish=pilot.LAST_STEP)
    assert p.plan.quest == other  # refused while still lacking Madness Ore

    # Obtaining Madness Ore wakes The Antipodean Hammer immediately.
    carried["ore"] = 1
    s.cur = {
        **s.cur,
        "possessions": {
            "items_complete": True,
            "items": [{"id": "0x00016B6D", "count": 1, "ft": 35, "name": "Madness Ore"}],
        },
    }
    log[other] = "Sold stolen goods to Ongar."
    _run_planner_cycle(p, 35, wish=pilot.MOVED_ON)
    assert hammer.casefold() not in commitment.active_rested_quests(s, s.cur, journal=log)
    assert p.plan.quest == hammer


def test_standstill_rest_ignores_arrows_and_potions_but_wakes_on_quest_item_level_or_completed_quest(
    flying, monkeypatch
):
    tax = "Taxonomy of Obsession"
    other = "Independent Thievery"
    log = {
        tax: "Bring Mirili specimens.",
        other: "Sell stolen goods to Ongar.",
    }
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    monkeypatch.setattr(pilot.quest_spots, "silent", lambda _s, q: "210 decisions" if q == tax else None)
    monkeypatch.setattr(pilot.quest_news, "stuck", lambda _s, _q: False)
    s, p = flying(life._Mind("plan_1"), life._Planner())
    s._stash = {"containers": {}, "hours": 1.0}
    s.saved_stats = {"level": 18, "skills": {}, "attributes": {}}
    s.quest_items = {"00055555"}
    s.completed_quests = []
    s.cur = {
        **s.cur,
        "possessions": {
            "items_complete": True,
            "items": [{"id": "0x0000000F", "count": 1000, "ft": 35, "name": "Gold"}],
        },
    }
    commitment.rest_quest(s, tax, entry=log[tax], silent_reason="210 decisions", turn=10, obs=s.cur)

    # Routine loot (arrows, healing potions, lockpicks, hammers) + 48h must NOT wake standstill.
    s._stash["hours"] = 49.0
    s.cur = {
        **s.cur,
        "possessions": {
            "items_complete": True,
            "items": [
                {"id": "0x0000000F", "count": 1000, "ft": 35, "name": "Gold"},
                {"id": "0x0008E33C", "count": 8, "ft": 34, "name": "Grummite Arrow"},
                {"id": "0x00009311", "count": 2, "ft": 40, "name": "Strong Potion of Healing"},
                {"id": "0x0000000A", "count": 5, "ft": 35, "name": "Lockpick"},
                {"id": "0x0000000C", "count": 3, "ft": 35, "name": "Repair Hammer"},
            ],
        },
    }
    assert tax.casefold() in commitment.active_rested_quests(s, s.cur, journal=log)

    # New quest/key item wakes it.
    s.cur = {
        **s.cur,
        "possessions": {
            "items_complete": True,
            "items": [
                *s.cur["possessions"]["items"],
                {"id": "0x00055555", "count": 1, "ft": 35, "name": "Specimen Jar"},
            ],
        },
    }
    assert tax.casefold() not in commitment.active_rested_quests(s, s.cur, journal=log)

    # Level up wakes it.
    s.cur = {**s.cur, "possessions": {"items_complete": True, "items": []}}
    commitment.rest_quest(s, tax, entry=log[tax], silent_reason="210 decisions", turn=20, obs=s.cur)
    s.saved_stats["level"] = 19
    assert tax.casefold() not in commitment.active_rested_quests(s, s.cur, journal=log)

    # Completing another quest wakes it.
    commitment.rest_quest(s, tax, entry=log[tax], silent_reason="210 decisions", turn=30, obs=s.cur)
    s.completed_quests = ["Canvas the Castle"]
    assert tax.casefold() not in commitment.active_rested_quests(s, s.cur, journal=log)


def test_switching_to_unstarted_lead_clears_stale_focus_and_rests_failed_lead_on_switch(
    flying, monkeypatch
):
    museum = "The Museum of Oddities"
    other = "Independent Thievery"
    log = {
        museum: "Bring oddities to Una Armina.",
        other: "Sell stolen goods to Ongar.",
    }
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    monkeypatch.setattr(pilot.quest_spots, "silent", lambda _s, _q: None)
    monkeypatch.setattr(pilot.quest_news, "stuck", lambda _s, _q: False)
    monkeypatch.setattr(pilot.revisits, "holds_back", lambda _s, _q: False)
    from vibqa.play import talk

    monkeypatch.setattr(
        talk,
        "leads",
        lambda _s: [
            {"title": "Canvas the Castle", "area": "Chorrol", "line": "Side",
             "start": "Ask Countess Valga about the painting."},
            {"title": "Infiltration", "area": "Leyawiin", "line": "Fighters Guild",
             "start": "After Information Gathering, ask Modryn Oreyn about Infiltrate."},
        ],
    )
    log["Information Gathering"] = "Question Ajum-Kajin."
    planner = life._Planner(
        _plan_reply("Canvas the Castle", {"type": "ask", "query": "Countess Valga"}),
        _plan_reply(other, {"type": "travel", "query": "Ongar"}),
    )
    s, p = flying(life._Mind("plan_1"), planner)
    s._stash = {"containers": {}}
    s.quest_catalog = {
        1: SimpleNamespace(title="Information Gathering"),
        2: SimpleNamespace(title="Light the Dragonfires"),
    }
    p.focus = focus.Focus(museum, log[museum])
    p.plan = pilot.Plan(
        "Museum plan.",
        [pilot.Step({"type": "ask", "query": "Una"}, "ask")],
        quest=museum,
        turn=1,
        journal=p._journal(),
    )
    p.plan.steps[0].state = "failed"

    # Switching to unstarted lead Canvas the Castle clears stale focus (no Museum hijack!).
    _run_planner_cycle(p, 10, wish=f"{pilot.FAILED}ask Una (searched)")
    assert p.focus is None
    assert p.plan.quest == "Canvas the Castle"

    # Simulate running the lead step without the quest entering the journal.
    step = p.plan.open[0]
    p._doing, p._ends = ("ask Countess Valga", "ask", step), ["done"]
    p._judge(11)
    assert step.state == "done"

    # Switching away rests Canvas the Castle as unstarted_lead.
    _run_planner_cycle(p, 20)
    rested = commitment.active_rested_quests(s, s.cur, journal=log)
    assert "canvas the castle" in rested
    assert rested["canvas the castle"].kind == "unstarted_lead"

    # fresh_lead_cards excludes both rested leads AND prereq-gated Infiltration.
    cards = commitment.fresh_lead_cards(s, rested=rested, journal=log, limit=6)
    assert cards == []


def test_deadlock_free_fallback_releases_oldest_rested_quest_when_no_other_quest_or_lead_exists(
    flying, monkeypatch
):
    q1, q2 = "Taxonomy of Obsession", "The Museum of Oddities"
    log = {q1: "Bring Mirili specimens.", q2: "Bring Una oddities."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    monkeypatch.setattr(pilot.quest_spots, "silent", lambda _s, _q: None)
    monkeypatch.setattr(pilot.quest_news, "stuck", lambda _s, _q: False)
    from vibqa.play import alignment, quest_things, talk

    monkeypatch.setattr(alignment, "refuses", lambda _s, _q: None)
    monkeypatch.setattr(quest_things, "theft", lambda _s, _q: None)
    monkeypatch.setattr(talk, "leads", lambda _s: [])
    s, _ = flying(life._Mind("plan_1"), life._Planner())
    s._stash = {"containers": {}}
    commitment.rest_quest(s, q1, entry=log[q1], silent_reason="stalled", turn=10, obs=s.cur)
    commitment.rest_quest(s, q2, entry=log[q2], silent_reason="stalled", turn=25, obs=s.cur)

    active = commitment.active_rested_quests(s, s.cur, journal=log)
    assert q1.casefold() not in active
    assert q2.casefold() in active


def test_plan_state_lineage_cutover_restores_rested_quests_at_save_cut(flying, tmp_path, monkeypatch):
    q1 = "Information Gathering"
    log = {q1: "Find out who leads the Blackwood Company."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    s1_dir = tmp_path / "ai_1" / "situation"
    s1_dir.mkdir(parents=True)
    rq = commitment.RestedQuest(
        quest=q1,
        kind="disposition",
        reason="wants disposition 90",
        entry=log[q1],
        basis={"speechcraft": 30, "gold": 1000},
        rested_turn=15,
    )
    row_at_cut = {
        "t": 20,
        **commitment.build_plan_state_row(
            strategy="Switch to fresh work.",
            goal="quests",
            who="Neutral.",
            steps=[],
            rested_quests={q1.casefold(): rq.to_dict()},
        ),
    }
    row_after_cut = {
        "t": 80,
        **commitment.build_plan_state_row(
            strategy="Later branch.",
            goal="quests",
            who="Neutral.",
            steps=[],
            rested_quests={
                "other quest": commitment.RestedQuest(
                    quest="Other Quest", kind="standstill", reason="later", rested_turn=75
                ).to_dict()
            },
        ),
    }
    with (s1_dir / pilot.STATE).open("w", encoding="utf-8") as fh:
        fh.write(json.dumps(row_at_cut) + "\n")
        fh.write(json.dumps(row_after_cut) + "\n")
    _write_node(tmp_path, "ai_1_t00050", "ai_1", 50, parent="seed:start")

    s, p = flying(life._Mind())
    s._stash = {"containers": {}, "rested_quests": {"stale": {"quest": "Stale", "kind": "standstill"}}}
    s.dir = tmp_path / "ai_2"
    s.dir.mkdir()
    s.opt.from_node = "ai_1_t00050"
    p._go_on({}, 0)

    restored = commitment.serialize_rested_quests(s)
    assert list(restored) == [q1.casefold()]
    assert restored[q1.casefold()]["kind"] == "disposition"


def _write_ai1182_state(tmp_path, *, node_id, row_t, row):
    s1_dir = tmp_path / "ai_1" / "situation"
    s1_dir.mkdir(parents=True, exist_ok=True)
    with (s1_dir / pilot.STATE).open("w", encoding="utf-8") as fh:
        fh.write(json.dumps({"t": row_t, **row}) + "\n")
    _write_node(tmp_path, node_id, "ai_1", row_t + 10, parent="seed:start")


def test_ai1182_second_death_leave_note_drops_steps_to_deadly_place_keeps_strategy_and_focus(
    flying, tmp_path, monkeypatch
):
    q = "Unfinished Business"
    entry = (
        "Maglir tells me his contract was to find the scholar Brenus Astis' journal "
        "within Fallen Rock Cave."
    )
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: {q: entry})
    row = commitment.build_plan_state_row(
        strategy="Recover Brenus Astis' Journal from Fallen Rock Cave.",
        goal="quests",
        who="Assassin.",
        steps=[
            {"action": {"type": "travel", "query": q}, "why": "Route to Fallen Rock Cave.", "state": "open"},
            {"action": {"type": "loot"}, "why": "Cave containers.", "state": "open"},
            {
                "action": {"type": "travel", "query": "Modryn Oreyn"},
                "why": "Deliver journal.",
                "needs": "Brenus Astis' Journal",
                "state": "open",
            },
        ],
        focus_state={"quest": q, "entry": entry},
        plan_quest=q,
        plan_turn=1,
    )
    _write_ai1182_state(tmp_path, node_id="ai_1_t00020", row_t=10, row=row)
    s, p = flying(life._Mind())
    s._stash = {"containers": {}}
    s.cur["cell_id"] = "00028F90"
    s.opt.career = {
        "losses": [
            {"cell": "0002A576", "place": "Fallen Rock Cave", "foes": {"Wraith": 1}, "reason": "dead"},
            {"cell": "0002A576", "place": "Fallen Rock Cave", "foes": {"Wraith": 1}, "reason": "dead"},
        ]
    }
    s.dir = tmp_path / "ai_2"
    s.dir.mkdir()
    s.opt.from_node = "ai_1_t00020"
    lost = (
        "You died: Fallen Rock Cave, with 1 Wraith near you. This is an earlier save. "
        "That makes 2 times. Leave this place for later: do something else, and come back stronger "
        "or by another way."
    )
    seen = {"place": "West Weald Inn", "lost_before": lost, "nearby": []}
    p._go_on(seen, 0)
    assert p.focus is not None and p.focus.quest == q
    assert p.plan is not None and p.plan.quest == q
    assert "Leave this place for later" in p.plan.strategy
    assert p.plan.steps == []
    why = p._why_plan(seen, 0)
    assert why is not None
    assert "she goes on from an earlier save" in why and "Leave this place for later" in why
    assert not any(m.key == "plan_1" for m in p._moves(seen, lambda a: a))


def test_ai1182_second_death_inside_expedition_keeps_expedition_and_drops_open_steps(
    flying, tmp_path, monkeypatch
):
    q = "Darkfathom Hunt"
    entry = "Clear the cavern."
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: {q: entry})
    exp = commitment.Expedition(quest=q, entry=entry, kind="dungeon", root_cell="00033C7D")
    row = commitment.build_plan_state_row(
        strategy="Press deeper carefully.",
        goal="quests",
        who="Scout.",
        steps=[
            {"action": {"type": "go_to", "ref": "00033C99"}, "why": "Next chamber.", "state": "open"},
            {"action": {"type": "loot"}, "why": "Check crates.", "state": "open"},
        ],
        focus_state={"quest": q, "entry": entry},
        expedition=exp,
        plan_quest=q,
        plan_turn=4,
    )
    _write_ai1182_state(tmp_path, node_id="ai_1_t00020", row_t=10, row=row)
    s, p = flying(life._Mind())
    s._stash = {"containers": {}}
    s.cur["cell_id"] = "00028F90"
    s.opt.career = {
        "losses": [
            {"cell": "00033C7D", "place": "Darkfathom Cave", "foes": {"Clannfear": 2}, "reason": "dead"},
            {"cell": "00033C7D", "place": "Darkfathom Cave", "foes": {"Clannfear": 1}, "reason": "dead"},
        ]
    }
    s.dir = tmp_path / "ai_2"
    s.dir.mkdir()
    s.opt.from_node = "ai_1_t00020"
    lost = (
        "You died: Darkfathom Cave, with 1 Clannfear near you. This is an earlier save. "
        "That makes 2 times. Leave this place for later: do something else, and come back stronger "
        "or by another way."
    )
    p._go_on({"place": "West Weald Inn", "lost_before": lost, "nearby": []}, 0)
    assert p.expedition is not None and p.expedition.root_cell == "00033C7D"
    assert p.focus is not None and p.focus.quest == q
    assert p.plan is not None and "Leave this place for later" in p.plan.strategy
    assert p.plan.steps == []


def test_ai1182_first_death_or_harmless_prefix_or_unrelated_save_keeps_safe_steps(
    flying, tmp_path, monkeypatch
):
    q = "Unfinished Business"
    entry = "Find Brenus Astis' journal within Fallen Rock Cave."
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: {q: entry, "Weynon Priory": "Listen."})
    cave_losses = [
        {"cell": "0002A576", "place": "Fallen Rock Cave", "foes": {"Wraith": 1}, "reason": "dead"},
        {"cell": "0002A576", "place": "Fallen Rock Cave", "foes": {"Wraith": 1}, "reason": "dead"},
    ]
    leave_note = (
        "You died: Fallen Rock Cave, with 1 Wraith near you. This is an earlier save. "
        "That makes 2 times. Leave this place for later: do something else, and come back stronger "
        "or by another way."
    )

    # A: First death -> keep all steps open.
    dir_a = tmp_path / "case_a"
    row_a = commitment.build_plan_state_row(
        strategy="Recover Brenus Astis' Journal from Fallen Rock Cave.",
        goal="quests",
        who="Assassin.",
        steps=[
            {"action": {"type": "travel", "query": q}, "why": "Route to Fallen Rock Cave.", "state": "open"},
            {"action": {"type": "loot"}, "why": "Cave containers.", "state": "open"},
            {"action": {"type": "travel", "query": "Modryn Oreyn"}, "why": "Deliver.", "state": "open"},
        ],
        focus_state={"quest": q, "entry": entry},
        plan_quest=q,
    )
    _write_ai1182_state(dir_a, node_id="ai_1_t00020", row_t=10, row=row_a)
    sa, pa = flying(life._Mind())
    sa._stash = {"containers": {}}
    sa.opt.career = {"losses": cave_losses[:1]}
    sa.dir = dir_a / "ai_2"
    sa.dir.mkdir()
    sa.opt.from_node = "ai_1_t00020"
    pa._go_on(
        {
            "place": "West Weald Inn",
            "lost_before": (
                "You died: Fallen Rock Cave. This is an earlier save. "
                "Do it differently this time, or do something else first and come back."
            ),
        },
        0,
    )
    assert pa.plan is not None and len(pa.plan.steps) == 3

    # B: Second death with harmless local prefix -> keep prefix, drop trip and trailing steps.
    dir_b = tmp_path / "case_b"
    row_b = commitment.build_plan_state_row(
        strategy="Recover Brenus Astis' Journal from Fallen Rock Cave.",
        goal="quests",
        who="Assassin.",
        steps=[
            {"action": {"type": "repair"}, "why": "Mend gear at the inn.", "state": "open"},
            {"action": {"type": "travel", "query": q}, "why": "Route to Fallen Rock Cave.", "state": "open"},
            {"action": {"type": "loot"}, "why": "Cave containers.", "state": "open"},
        ],
        focus_state={"quest": q, "entry": entry},
        plan_quest=q,
    )
    _write_ai1182_state(dir_b, node_id="ai_1_t00020", row_t=10, row=row_b)
    sb, pb = flying(life._Mind())
    sb._stash = {"containers": {}}
    sb.cur["cell_id"] = "00028F90"
    sb.opt.career = {"losses": cave_losses}
    sb.dir = dir_b / "ai_2"
    sb.dir.mkdir()
    sb.opt.from_node = "ai_1_t00020"
    pb._go_on({"place": "West Weald Inn", "lost_before": leave_note}, 0)
    assert pb.plan is not None and [st.action for st in pb.plan.steps] == [{"type": "repair"}]

    # C: Second death in Fallen Rock Cave, rolled back to unrelated save -> keep safe step.
    dir_c = tmp_path / "case_c"
    row_c = commitment.build_plan_state_row(
        strategy="Stand still and listen to Martin's speech.",
        goal="none",
        who="Warrior.",
        steps=[{"action": {"type": "listen"}, "why": "Martin is speaking.", "state": "open"}],
        focus_state={"quest": "Weynon Priory", "entry": "Listen."},
        plan_quest="Weynon Priory",
    )
    _write_ai1182_state(dir_c, node_id="ai_1_t00020", row_t=10, row=row_c)
    sc, pc = flying(life._Mind())
    sc._stash = {"containers": {}}
    sc.cur["cell_id"] = "00024B24"
    sc.opt.career = {"losses": cave_losses}
    sc.dir = dir_c / "ai_2"
    sc.dir.mkdir()
    sc.opt.from_node = "ai_1_t00020"
    pc._go_on({"place": "Cloud Ruler Temple", "lost_before": leave_note}, 0)
    assert pc.plan is not None and [st.action for st in pc.plan.steps] == [{"type": "listen"}]


def test_ai1189_after_a_loss_await_news_holds_game_for_first_plan_before_moving(
    flying, tmp_path, monkeypatch
):
    import time

    from vibqa.play.drivers import Decision

    q = "Assassination"
    entry = "Kill Havilstein Hoar-Blood at Gnoll Mountain."
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: {q: entry})
    row = commitment.build_plan_state_row(
        strategy="Assassinate Havilstein.",
        goal="quests",
        who="Assassin.",
        steps=[
            {"action": {"type": "travel", "query": "Gnoll Mountain"}, "why": "Go there.", "state": "open"},
        ],
        focus_state={"quest": q, "entry": entry},
        plan_quest=q,
        plan_turn=1,
    )
    _write_ai1182_state(tmp_path, node_id="ai_1_t00020", row_t=10, row=row)
    new_reply = {
        "strategy": "Postpone the assassination.",
        "quest": q,
        "steps": [{"action": {"type": "ask", "ref": "00028F97"}, "why": "Ask at the inn."}],
    }
    planner = life._Planner(new_reply)

    def slow_plan(goal, recent, strategy, seen, turn):
        time.sleep(0.06)
        planner.asked.append(seen["why_you_are_asked"])
        return Decision(reply=planner.plans.popleft(), cost_usd=0.01)

    planner.plan = slow_plan
    s, p = flying(life._Mind("plan_1"), planner)
    s._stash = {"containers": {}}
    s.name_of = lambda ref, _base=None: "Else God-Hater"
    held = []
    s.stand_still = lambda *, paused=False: held.append(paused)
    s.dir = tmp_path / "ai_2"
    s.dir.mkdir()
    s.opt.from_node = "ai_1_t00020"
    lost = (
        "You died: Near Fort Caractacus, with 1 Havilstein Hoar-Blood near you. This is an earlier save. "
        "Do it differently this time, or do something else first and come back."
    )
    nearby = [{"ref": "00028F97", "type": "NPC_", "name": "Else God-Hater", "dist": 120.0}]
    reply, _ = p.consult(
        {"place": "West Weald Inn", "lost_before": lost, "nearby": nearby},
        0,
        "",
        nearby_refs={"00028F97"},
    )
    assert held == []
    assert len(s.held) >= 1 and all(phase == "think" and not h for phase, h, _ in s.held)
    assert reply["action"] == {"type": "ask", "ref": "00028F97"}
    assert planner.asked and planner.asked[0].startswith(pilot.AFTER_A_LOSS)


def test_ai1189_planner_failure_or_timeout_after_loss_falls_back_to_old_plan(
    flying, tmp_path, monkeypatch
):
    from vibqa.play.drivers import Decision

    q = "Assassination"
    entry = "Kill Havilstein Hoar-Blood at Gnoll Mountain."
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: {q: entry})
    row = commitment.build_plan_state_row(
        strategy="Assassinate Havilstein.",
        goal="quests",
        who="Assassin.",
        steps=[
            {"action": {"type": "travel", "query": "Gnoll Mountain"}, "why": "Go there.", "state": "open"},
        ],
        focus_state={"quest": q, "entry": entry},
        plan_quest=q,
        plan_turn=1,
    )
    lost = (
        "You died: Near Fort Caractacus, with 1 Havilstein Hoar-Blood near you. This is an earlier save. "
        "Do it differently this time, or do something else first and come back."
    )

    # A: Planner returns error -> holds briefly, then falls back to restored old plan.
    dir_a = tmp_path / "fail_a"
    _write_ai1182_state(dir_a, node_id="ai_1_t00020", row_t=10, row=row)
    planner_a = life._Planner()
    planner_a.plan = lambda *a: Decision(reply=None, error="provider down")
    sa, pa = flying(life._Mind("plan_1"), planner_a)
    sa._stash = {"containers": {}}
    held_a = []
    sa.stand_still = lambda *, paused=False: held_a.append(paused)
    sa.dir = dir_a / "ai_2"
    sa.dir.mkdir()
    sa.opt.from_node = "ai_1_t00020"
    reply_a, _ = pa.consult({"place": "West Weald Inn", "lost_before": lost, "nearby": []}, 0, "")
    assert held_a == []
    assert reply_a["action"] == {"type": "travel", "query": "Gnoll Mountain"}

    # B: Planner times out -> keeps running live think slices up to timeout, then falls back to old plan.
    dir_b = tmp_path / "fail_b"
    _write_ai1182_state(dir_b, node_id="ai_1_t00020", row_t=10, row=row)
    gate = threading.Event()
    planner_b = life._Planner({"strategy": "Late.", "steps": []})
    planner_b.plan = lambda *a: (gate.wait(3), Decision(reply=planner_b.plans[0], cost_usd=0.01))[1]
    sb, pb = flying(life._Mind("plan_1"), planner_b)
    sb._stash = {"containers": {}}
    pb.planner._timeout = 0.04
    held_b = []
    sb.stand_still = lambda *, paused=False: held_b.append(paused)
    sb.dir = dir_b / "ai_2"
    sb.dir.mkdir()
    sb.opt.from_node = "ai_1_t00020"
    try:
        reply_b, _ = pb.consult({"place": "West Weald Inn", "lost_before": lost, "nearby": []}, 0, "")
    finally:
        gate.set()
    assert held_b == []
    assert len(sb.held) >= 1 and all(phase == "think" and not h for phase, h, _ in sb.held)
    assert reply_b["action"] == {"type": "travel", "query": "Gnoll Mountain"}


def test_ai1189_restart_without_loss_or_with_menu_open_does_not_hold(flying, tmp_path, monkeypatch):
    from vibqa.play.drivers import Decision

    q = "Assassination"
    entry = "Kill Havilstein Hoar-Blood at Gnoll Mountain."
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: {q: entry})
    row = commitment.build_plan_state_row(
        strategy="Assassinate Havilstein.",
        goal="quests",
        who="Assassin.",
        steps=[
            {"action": {"type": "travel", "query": "Gnoll Mountain"}, "why": "Go there.", "state": "open"},
        ],
        focus_state={"quest": q, "entry": entry},
        plan_quest=q,
        plan_turn=1,
    )
    lost = (
        "You died: Near Fort Caractacus, with 1 Havilstein Hoar-Blood near you. This is an earlier save. "
        "Do it differently this time, or do something else first and come back."
    )

    # A: Restart without a loss -> does not hold for the first plan.
    dir_a = tmp_path / "no_loss"
    _write_ai1182_state(dir_a, node_id="ai_1_t00020", row_t=10, row=row)
    gate_a = threading.Event()
    planner_a = life._Planner({"strategy": "New.", "steps": []})
    planner_a.plan = lambda *a: (gate_a.wait(3), Decision(reply=planner_a.plans[0], cost_usd=0.01))[1]
    sa, pa = flying(life._Mind("plan_1"), planner_a)
    sa._stash = {"containers": {}}
    held_a = []
    sa.stand_still = lambda *, paused=False: held_a.append(paused)
    sa.dir = dir_a / "ai_2"
    sa.dir.mkdir()
    sa.opt.from_node = "ai_1_t00020"
    try:
        reply_a, _ = pa.consult({"place": "West Weald Inn", "nearby": []}, 0, "")
    finally:
        gate_a.set()
    assert held_a == []
    assert reply_a["action"] == {"type": "travel", "query": "Gnoll Mountain"}

    # B: Restart with loss and menu open -> does not hold.
    dir_b = tmp_path / "menu_open"
    _write_ai1182_state(dir_b, node_id="ai_1_t00020", row_t=10, row=row)
    gate_b = threading.Event()
    planner_b = life._Planner({"strategy": "New.", "steps": []})
    planner_b.plan = lambda *a: (gate_b.wait(3), Decision(reply=planner_b.plans[0], cost_usd=0.01))[1]
    sb, pb = flying(life._Mind("pick_0"), planner_b)
    sb._stash = {"containers": {}}
    held_b = []
    sb.stand_still = lambda *, paused=False: held_b.append(paused)
    sb.dir = dir_b / "ai_2"
    sb.dir.mkdir()
    sb.opt.from_node = "ai_1_t00020"
    menu = {"kind": "dialogue", "options": [{"i": 0, "label": "Goodbye"}]}
    try:
        reply_b, _ = pb.consult({"place": "West Weald Inn", "lost_before": lost, "menu": menu}, 0, "")
    finally:
        gate_b.set()
    assert held_b == []
    assert reply_b["action"] == {"type": "menu_select", "option": 0}


def test_ai1189_steps_away_from_loss_strips_near_prefix_for_outdoor_deaths(flying, tmp_path, monkeypatch):
    q = "Assassination"
    entry = "Find Havilstein Hoar-Blood."
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: {q: entry})
    row = commitment.build_plan_state_row(
        strategy="Track Havilstein.",
        goal="quests",
        who="Assassin.",
        steps=[
            {"action": {"type": "travel", "query": "Gnoll Mountain"}, "why": "Head up.", "state": "open"},
        ],
        focus_state={"quest": q, "entry": entry},
        plan_quest=q,
        plan_turn=1,
    )
    _write_ai1182_state(tmp_path, node_id="ai_1_t00020", row_t=10, row=row)
    s, p = flying(life._Mind())
    s._stash = {"containers": {}}
    s.cur["cell_id"] = "00028F90"
    s.opt.career = {
        "losses": [
            {"cell": "00001234", "place": "Near Gnoll Mountain", "foes": {"Havilstein": 1}, "reason": "dead"},
            {"cell": "00001234", "place": "Near Gnoll Mountain", "foes": {"Havilstein": 1}, "reason": "dead"},
        ]
    }
    s.dir = tmp_path / "ai_2"
    s.dir.mkdir()
    s.opt.from_node = "ai_1_t00020"
    lost = (
        "You died: Near Gnoll Mountain, with 1 Havilstein Hoar-Blood near you. This is an earlier save. "
        "That makes 2 times. Leave this place for later: do something else, and come back stronger "
        "or by another way."
    )
    p._go_on({"place": "West Weald Inn", "lost_before": lost, "nearby": []}, 0)
    assert p.plan is not None and p.plan.steps == []
    assert p.focus is not None and p.focus.quest == q


def test_ai1194_deaths_at_weighs_way_cells_and_outdoor_foot_corridor_and_annotates_survey(flying):
    # Tamriel exterior cells around (-100900, 13000): grid (-25, 3) and adjacent (-24, 3).
    gate_cell_a = 0x00007D59  # (-25, 3)
    gate_cell_b = 0x00007D38  # (-24, 3)
    start_cell = 0x00007C00   # (-20, 3) east of the gate
    dest_cell = 0x00007E00    # (-35, 3) far west past the gate
    away_cell = 0x00007B00    # (-15, 3) east, walking away from the gate
    cells = {
        gate_cell_a: SimpleNamespace(world=0x3C, grid=(-25, 3)),
        gate_cell_b: SimpleNamespace(world=0x3C, grid=(-24, 3)),
        start_cell: SimpleNamespace(world=0x3C, grid=(-20, 3)),
        dest_cell: SimpleNamespace(world=0x3C, grid=(-35, 3)),
        away_cell: SimpleNamespace(world=0x3C, grid=(-15, 3)),
    }
    s, p = flying(life._Mind())
    s.world = SimpleNamespace(_cells=cells, place=lambda _c: "")
    s.saved_stats = {"level": 20}
    s.cur["cell_id"] = "00007C00"
    s.cur["pos"] = [-80000.0, 13000.0, 100.0]
    losses = [
        {
            "cell": "00007D59",
            "place": "Near A Gate to Oblivion",
            "foes": {"Storm Atronach": 1},
            "level": 20,
            "reason": "dead",
        },
        {
            "cell": "00007D38",
            "place": "Near A Gate to Oblivion",
            "foes": {"Daedroth": 1},
            "level": 20,
            "reason": "dead",
        },
    ]
    s.opt.career = {"losses": losses}

    # Explicit way_cells passing gate_cell_b matches both adjacent exterior loss cells.
    via_cells = commitment.deaths_at(
        s,
        way_cells=["00007D38"],
        level=20,
    )
    assert len(via_cells) == 2

    # Foot-walk corridor past the gate matches both loss cells.
    via_corridor = commitment.deaths_at(
        s,
        origin_cell="00007C00",
        origin_pos=[-80000.0, 13000.0, 100.0],
        dest_points=[("00007E00", [-141000.0, 13000.0, 100.0])],
        level=20,
    )
    assert len(via_corridor) == 2

    # Walking away from a death cell behind the start does not match.
    assert (
        commitment.deaths_at(
            s,
            origin_cell="00007C00",
            origin_pos=[-96000.0, 13000.0, 100.0],
            dest_points=[("00007B00", [-60000.0, 13000.0, 100.0])],
            level=20,
        )
        == []
    )

    # Fast travel starting near the destination (by_map_from) bypasses the gate corridor.
    ft_offer = {
        "i": 0,
        "name": "Aloe Vera",
        "cell": "00007E00",
        "pos": [-141000.0, 13000.0, 100.0],
        "dist": 72000,
        "by_map_from": {"cell": "00007E00", "pos": [-140000.0, 13000.0, 100.0]},
    }
    assert commitment.way_deaths(s, ft_offer, origin_cell=s.cur["cell_id"], origin_pos=s.cur["pos"]) == []

    # Long foot-walk survey offer is annotated with [DANGER: died 2 times on this way (...)].
    walk_offer = {
        "i": 0,
        "name": "Aloe Vera",
        "cell": "00007E00",
        "pos": [-141000.0, 13000.0, 100.0],
        "dist": 72000,
    }
    rows = p._moves(
        {"nearby": [], "survey_query": "Aloe Vera", "survey": [walk_offer]},
        lambda a: a,
    )
    found_0 = next(r for r in rows if r.key == "found_0")
    assert "[DANGER: died 2 times on this way (Near A Gate to Oblivion:" in found_0.text
    assert "Storm Atronach" in found_0.text and "Daedroth" in found_0.text

    # Play-side `on_the_way` / `way_danger` field is also surfaced in `[DANGER: ...]`.
    on_way_rows = M.listed(
        {"survey_query": "Aloe Vera", "survey": [{**walk_offer, "on_the_way": "open Oblivion Gate"}]},
        allowed=lambda a: a,
    )
    assert "[DANGER: open Oblivion Gate]" in next(r for r in on_way_rows if r.key == "found_0").text


def test_ai1194_way_deaths_matches_indoor_destination_site_and_via_ref_without_way_cells(flying):
    ext_start = 0x00007C00   # (-20, 3)
    ext_gate = 0x00007D59    # (-25, 3)
    ext_door = 0x00007E00    # (-35, 3)
    mine_top = 0x00015E45
    mine_low = 0x00015E46
    safe_cave = 0x00022000
    cells = {
        ext_start: SimpleNamespace(world=0x3C, grid=(-20, 3)),
        ext_gate: SimpleNamespace(world=0x3C, grid=(-25, 3)),
        ext_door: SimpleNamespace(world=0x3C, grid=(-35, 3)),
        mine_top: SimpleNamespace(world=None, grid=None),
        mine_low: SimpleNamespace(world=None, grid=None),
        safe_cave: SimpleNamespace(world=None, grid=None),
    }
    mine_site = frozenset({(0, mine_top), (0, mine_low)})
    safe_site = frozenset({(0, safe_cave)})

    def space_of(cid):
        val = int(commitment.norm_cell(cid), 16)
        return (1, 0x3C) if val in (ext_start, ext_gate, ext_door) else (0, val)

    def site_of(cid):
        val = int(commitment.norm_cell(cid), 16)
        if val in (mine_top, mine_low):
            return mine_site
        if val == safe_cave:
            return safe_site
        return frozenset()

    s, p = flying(life._Mind())
    s.world = SimpleNamespace(
        _cells=cells,
        _by_ref={
            0x0009CAFE: SimpleNamespace(
                cell=ext_door,
                approach=(-141000.0, 13000.0, 100.0, 0.0),
                pos=(-141000.0, 13000.0, 100.0),
            )
        },
        space_of=space_of,
        site=site_of,
        place=lambda c: "Pillaged Mine" if int(commitment.norm_cell(c), 16) in (mine_top, mine_low) else "",
    )
    s.saved_stats = {"level": 20}
    s.cur["cell_id"] = "00007C00"
    s.cur["pos"] = [-80000.0, 13000.0, 100.0]
    losses = [
        {
            "cell": "00015E45",
            "place": "Pillaged Mine",
            "foes": {"Ogre": 1},
            "level": 20,
            "reason": "dead",
        },
        {
            "cell": "00015E46",
            "place": "Pillaged Mine",
            "foes": {"Minotaur": 1},
            "level": 20,
            "reason": "dead",
        },
        {
            "cell": "00007D59",
            "place": "Near A Gate to Oblivion",
            "foes": {"Storm Atronach": 1},
            "level": 20,
            "reason": "dead",
        },
    ]
    s.opt.career = {"losses": losses}

    # 1. Indoor destination without way_cells matches its own cell and connected lower hall.
    mine_offer = {"i": 0, "name": "Cairn Bolete", "cell": "00015E45", "dist": 1311}
    assert len(commitment.way_deaths(s, mine_offer, level=20)) == 2
    assert len(
        commitment.way_deaths(
            s,
            mine_offer,
            origin_cell="00007C00",
            origin_pos=[-80000.0, 13000.0, 100.0],
            level=20,
        )
    ) == 2

    rows = p._moves(
        {"nearby": [], "survey_query": "Cairn Bolete", "survey": [mine_offer]},
        lambda a: a,
    )
    found_0 = next(r for r in rows if r.key == "found_0")
    assert "[DANGER: died 2 times on this way (Pillaged Mine:" in found_0.text
    assert "Ogre" in found_0.text and "Minotaur" in found_0.text

    # Existing play-side `danger` prevents duplicate `way_deaths` annotation.
    with_danger = {**mine_offer, "danger": "Pillaged Mine: died there 2 times"}
    danger_rows = p._moves(
        {"nearby": [], "survey_query": "Cairn Bolete", "survey": [with_danger]},
        lambda a: a,
    )
    danger_0 = next(r for r in danger_rows if r.key == "found_0")
    assert "[DANGER: Pillaged Mine: died there 2 times]" in danger_0.text
    assert "on this way" not in danger_0.text

    # 2. Inside the occupied indoor site, way_deaths skips it while verify_leave still matches.
    for inside_cell in ("00015E45", "00015E46"):
        assert (
            commitment.way_deaths(
                s,
                mine_offer,
                origin_cell=inside_cell,
                origin_pos=[0.0, 0.0, 0.0],
                level=20,
            )
            == []
        )
    s.cur["cell_id"] = "00015E45"
    exp = commitment.Expedition(
        quest="Gather",
        entry="",
        kind="dungeon",
        root_cell="00015E45",
        region_cells=["00015E45", "00015E46"],
    )
    ok, why = commitment.verify_leave(
        {"reason": "too_strong"},
        exp,
        session=s,
        obs=s.cur,
        player_level=20,
    )
    assert ok is True
    assert "Pillaged Mine" in why

    # 3. Safe indoor cave whose exterior via_ref door lies past an exterior death matches corridor.
    safe_offer = {
        "i": 0,
        "name": "Safe Cave Herb",
        "cell": "00022000",
        "via_ref": "0009CAFE",
    }
    ext_hits = commitment.way_deaths(
        s,
        safe_offer,
        origin_cell="00007C00",
        origin_pos=[-80000.0, 13000.0, 100.0],
        level=20,
    )
    assert [h["cell"] for h in ext_hits] == ["00007D59"]


def test_ai1208_cast_optional_ref_schema_planner_guidance_and_gone_hint(flying):
    assert 'cast {"item", "ref"}' in minds.PLANNER
    assert "going to jail" in minds.PLANNER and "paying the fine" in minds.PLANNER

    closed = minds.closed_plan()
    actions = closed["properties"]["steps"]["items"]["properties"]["action"]["anyOf"]
    cast_reqs = [
        row["required"]
        for row in actions
        if "cast" in (row["properties"]["type"].get("enum") or ())
    ]
    assert ["type", "item"] in cast_reqs
    assert ["type", "item", "ref"] in cast_reqs

    strict = codex_driver.closed_schema(closed)
    _assert_strict_openai_object(strict)

    plan_res = pilot.read_plan(
        {
            "strategy": "Cast Stark Reality on a dinner guest; choose going to jail if arrested.",
            "steps": [
                {
                    "action": {"type": "cast", "item": "Stark Reality", "ref": "000352AD"},
                    "why": "Hit all five guests during the dinner.",
                }
            ],
        }
    )
    assert plan_res is not None
    parsed_plan, _, _ = plan_res
    assert parsed_plan.steps[0].action == {
        "type": "cast",
        "item": "Stark Reality",
        "ref": "000352AD",
    }

    _s, p = flying(life._Mind())
    allowed = p._allowed({}, {"000352AD"}, 0, 0)
    ok_act = allowed({"type": "cast", "item": "Stark Reality", "ref": "000352AD"})
    assert ok_act is not None
    assert ok_act["type"] == "cast" and ok_act["item"] == "Stark Reality"
    assert int(ok_act["ref"], 16) == 0x000352AD
    assert allowed({"type": "cast", "item": "Stark Reality", "ref": "00099999"}) is None

    hint_text = "Stark Reality works on somebody else. Cast it with the ref of somebody alive nearby."
    step = pilot.Step({"type": "cast", "item": "Stark Reality"}, "cast quest spell")
    p.plan = pilot.Plan("Sanguine dinner.", [step], turn=1, journal=p._journal())
    p._doing = (M.same(step.action), "cast", step)
    p._ends = []
    p._wish = None
    p._hear({"last": {"action": "cast", "result": {"outcome": "gone", "hint": hint_text}}})
    p._judge(2, {})
    assert hint_text in p.since_plan[-1]
    assert step.tries == 1
    assert step.cut == 0
    assert p._wish is not None and p._wish.startswith(pilot.FAILED)


# --- AI-1226: uncast `cast` steps fail & reachable planned door survives `revisits.in_vain` ---

def test_ai1226_uncast_cast_step_fails_never_done_and_blocks_dependent_steps(flying, monkeypatch):
    monkeypatch.setattr(pilot.quest_uses, "castable", lambda _s, _item: False)
    monkeypatch.setattr(
        pilot.struck,
        "spells",
        lambda _s, _code, ashore=False: (
            [(40.0, SimpleNamespace(name="Open Average Lock"))] if ashore else []
        ),
    )

    # Case 1: [cast, go_to] on turn == plan.turn while swimming -> fails with underwater reason, wakes planner
    replan = _plan_reply(None, {"type": "survey", "query": "A Rusty Key"})
    s, p = flying(life._Mind("plan_1"), life._Planner(replan))
    s.cur["body"] = {"swimming": 1}
    cast_step = pilot.Step({"type": "cast", "item": "Open Average Lock"}, "open sunken gate")
    gate_step = pilot.Step({"type": "go_to", "ref": "00025D59"}, "activate unlocked gate")
    p.plan = pilot.Plan("Open gate.", [cast_step, gate_step], turn=10, journal=p._journal())
    p._settle({"nearby": []})
    assert cast_step.state == "failed"
    assert gate_step.state == "open"
    assert p._wish is not None and p._wish.startswith("a step failed: cast Open Average Lock")
    assert "swimming" in p._wish
    assert p._why_plan({}, 10) == p._wish
    p._wake_planner({}, 10)
    assert p.planning is not None
    assert "cast" in pilot.RESTS_ON
    assert p._waits() is True
    assert p.planning.done.wait(3)

    # Case 2: [go_to (done), cast, go_to] ashore -> fails with 4-clause message, never "done"
    s2, p2 = flying(life._Mind("plan_1"))
    s2.cur["body"] = {"swimming": 0}
    approach = pilot.Step({"type": "go_to", "ref": "00025D59"}, "approach gate", state="done")
    cast2 = pilot.Step({"type": "cast", "item": "Open Average Lock"}, "unlock gate")
    enter = pilot.Step({"type": "go_to", "ref": "00025D59"}, "activate gate")
    p2.plan = pilot.Plan("Unlock.", [approach, cast2, enter], turn=10, journal=p2._journal())
    p2._settle({"nearby": []})
    assert cast2.state == "failed"
    assert enter.state == "open"
    assert p2._wish is not None and p2._wish.startswith("a step failed: cast Open Average Lock")
    assert "no open quest gave her a spell of that name to cast" in p2._wish

    # Case 3: non-first uncastable `cast` behind `heal` (tries=1) breaks instead of skipping to `go_to`
    monkeypatch.setattr(pilot.care, "no_heal_now", lambda _s: None)
    s3, p3 = flying(life._Mind("plan_1"))
    s3.cur["body"] = {"swimming": 1}
    heal_step = pilot.Step({"type": "heal"}, "heal first", tries=1)
    cast3 = pilot.Step({"type": "cast", "item": "Open Average Lock"}, "unlock gate")
    enter3 = pilot.Step({"type": "go_to", "ref": "00025D59"}, "activate gate")
    p3.plan = pilot.Plan("Heal then unlock.", [heal_step, cast3, enter3], turn=10, journal=p3._journal())
    monkeypatch.setattr(p3, "_settle", lambda _seen: None)
    rows = p3._moves(
        {
            "hp": 50.0,
            "max_hp": 100.0,
            "nearby": [{"ref": "00025D59", "type": "DOOR", "name": "Gate", "dist": 100.0}],
        },
        lambda a: a,
    )
    assert [r.action["type"] for r in rows if r.source == "plan"] == ["heal"]
    assert all(r.key != "plan_2" for r in rows)


def test_ai1226_planned_door_step_survives_ambient_revisits_filter(flying, monkeypatch):
    monkeypatch.setattr(
        pilot.revisits,
        "in_vain",
        lambda _s, row, _q=None: (
            'you were in Darkfathom Cave 3 times for "Whom Gods Annoy"'
            if row.get("ref") == "00035A98" or row.get("leads_to") == "Darkfathom Cave"
            else None
        ),
    )
    monkeypatch.setattr(pilot.revisits, "holds_back", lambda _s, _q: False)
    door = {
        "ref": "00035A98",
        "type": "DOOR",
        "name": "Wood Door to Darkfathom Cave",
        "leads_to": "Darkfathom Cave",
        "dist": 353.0,
        "dz": 318.0,
        "in_view": True,
    }
    seen = {"nearby": [door], "hp": 332.0, "max_hp": 332.0}

    # Without a plan step targeting the door, ambient `door_..._00035A98` is still filtered.
    _s1, p1 = flying(life._Mind(), life._Planner(_plan_reply(None)))
    monkeypatch.setattr(p1, "_leads_on", lambda: ["Sins of the Father"])
    rows_ambient = p1._moves(seen, lambda a: a)
    assert all(r.action.get("ref") != "00035A98" for r in rows_ambient)

    # With an open plan step targeting 00035A98, `plan_1` stays at rows[0] and _obvious picks it.
    _s2, p2 = flying(life._Mind(), life._Planner(_plan_reply(None)))
    monkeypatch.setattr(p2, "_leads_on", lambda: ["Sins of the Father"])
    hood = pilot.Step({"type": "wear", "item": "Shrouded Hood"}, "wear hood", state="done")
    go_door = pilot.Step({"type": "go_to", "ref": "00035A98"}, "enter cave")
    shrine = pilot.Step({"type": "travel", "query": "Shrine of Sheogorath"}, "reach shrine")
    p2.plan = pilot.Plan("Enter Darkfathom.", [hood, go_door, shrine], turn=279, journal=p2._journal())
    rows_plan = p2._moves(seen, lambda a: a)
    assert rows_plan[0].key == "plan_1"
    assert rows_plan[0].source == "plan"
    assert rows_plan[0].action == {"type": "go_to", "ref": "00035A98"}
    obvious = p2._obvious(seen, rows_plan)
    assert obvious is not None and obvious.key == "plan_1"


def test_continuous_await_news_bails_out_to_combat_on_hp_loss_without_stale_plan_or_flight(
    flying, monkeypatch
):
    from vibqa.play.drivers import Decision

    log = {"Defense of Bruma": "Protect Martin."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    gate = threading.Event()
    planner = life._Planner()
    planner.plan = lambda *a: (
        gate.wait(5),
        Decision(reply=_plan_reply("Great Gate", {"type": "travel", "query": "0002756E"}), cost_usd=0.01),
    )[1]
    mind = life._Mind()
    s, p = flying(mind, planner)
    monkeypatch.setattr(p, "_foes", lambda: True)
    held: list[bool] = []
    s.stand_still = lambda *, paused=False: held.append(paused)
    s.cur = {**s.cur, "hp": 380.0, "possessions": {"max_hp": 437.0}}

    def drop_hp():
        s.cur = {**s.cur, "hp": 330.0}

    s.on_think = drop_hp
    p.plan = pilot.Plan(
        "Travel away.",
        [pilot.Step({"type": "travel", "query": "Old Place"}, "stale step")],
        quest="Defense of Bruma",
        turn=10,
        journal=p._journal(),
    )
    p._patience = 0.0
    p._plan_after = 0.0
    log["Great Gate"] = "The Great Gate has opened!"
    foe = {"ref": "FF005224", "type": "CREA", "name": "Storm Atronach", "dist": 140.0, "hostile": True}
    seen = {
        "hp": 380.0,
        "max_hp": 437.0,
        "nearby": [foe],
        "situation": {
            "hostiles": [foe],
            "options": [
                {
                    "id": "engage_guarded",
                    "summary": "Guarded on Storm Atronach",
                    "action": {"type": "attack", "ref": foe["ref"], "style": "guarded"},
                },
                {
                    "id": "survey_road_escape",
                    "summary": "Survey road to Bruma",
                    "action": {"type": "survey", "query": "path to Bruma"},
                },
            ],
        },
    }
    try:
        reply, _ = p.consult(seen, 17, "", nearby_refs={foe["ref"]})
    finally:
        gate.set()
    assert held == []
    assert p._combat_news_epoch == p.planner.epoch
    assert mind.asked
    offered_keys = set(mind.asked[0][1])
    assert "plan_1" not in offered_keys
    assert "survey_road_escape" not in offered_keys
    assert all(not k.startswith("leave_") for k in offered_keys)
    assert reply["action"]["type"] in ("attack", "heal", "drink", "protect")


def test_wake_planner_skips_expensive_planner_view_when_hostiles_are_nearby(flying, monkeypatch):
    calls: list[int] = []
    planner = life._Planner(_plan_reply(None), _plan_reply(None))
    s, p = flying(life._Mind(), planner)
    s.planner_view = lambda v: calls.append(1) or v
    p._plan_after = 0.0

    foe = {"ref": "FF005224", "type": "CREA", "name": "Wolf", "dist": 200.0, "hostile": True}
    s.cur = {**s.cur, "nearby": [foe]}
    monkeypatch.setattr(p, "_foes", lambda: True)
    p._wake_planner({"nearby": [foe], "situation": {"hostiles": [foe]}}, 1)
    assert calls == []
    assert p.planning.done.wait(3)
    p._take_plan(2)

    s.cur = {**s.cur, "nearby": []}
    monkeypatch.setattr(p, "_foes", lambda: False)
    p._wish = pilot.NO_MOVE
    p._plan_after = 0.0
    p._wake_planner({"nearby": []}, 3)
    assert calls == [1]
    assert p.planning.done.wait(3)


def test_ai1255_plan_quest_moved_calls_unread_multi_variant_stage_moved_on_not_complete(
    flying, monkeypatch
):
    q = "Goblin Trouble"
    log = {q: "Mirisa told me about the goblin war."}
    monkeypatch.setattr(pilot.quest_log, "current", lambda _s: dict(log))
    s, p = flying(life._Mind(), life._Planner(_plan_reply(q)))
    s.quest_catalog = {0x1234: SimpleNamespace(title=q, completes=frozenset({100}))}
    s.quest_updates = SimpleNamespace(
        complete=True, quests={0x1234: SimpleNamespace(completed=False)}
    )
    plan = pilot.Plan(
        "Help Mirisa.",
        [pilot.Step({"type": "travel", "query": "Timberscar Hollow"}, "find totem")],
        quest=q,
        turn=1,
        journal=p._journal(),
    )
    log.clear()  # stage 20 has multiple variants so quest_log.current omits the open quest
    assert p._plan_quest_moved(plan) == f'"{q}" moved on'

    s.quest_updates.quests[0x1234].completed = True
    assert p._plan_quest_moved(plan) == f'"{q}" is complete'
