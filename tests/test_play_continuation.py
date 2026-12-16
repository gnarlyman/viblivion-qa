from pathlib import Path
from types import SimpleNamespace

import pytest

from vibqa.play import advancement, judge, session, v3, walkthrough


def test_training_uses_saved_bonus_counters_and_separates_actual_gains():
    stats = dict(
        level=2, skill_advance_count=4, ready_to_level_up=False, attributes={"Endurance": 54},
        attribute_skill_counts=[{"Endurance": 8}],
    )
    assert advancement.training_progress(stats, {"attributes": {"Endurance": 50}}) == {
        "major_gains_left": 6, "gain_if_chosen": {"Endurance": 4},
        "base_attribute_changes": {"Endurance": 4},
    }
    assert not advancement.training_progress({"level": 2, "ready_to_level_up": True})
    raw = {"action": {"type": "consult", "topic": "attributes"}, "why": "Plan my next job."}
    action = v3.validate_reply_v3(raw, clean=True)["action"]
    s = SimpleNamespace(saved_stats=stats, training=None)
    result = session.PlaySession._skill_for(s, action)()
    assert result["attributes"]["Endurance"]["gains_to_4"] == 0
    assert result["frames"] == 0
    with pytest.raises(v3.P.ActionError):
        v3.validate_reply_v3(raw)


def test_focus_shares_one_major_budget_and_cannot_manufacture_progress():
    majors = ("Blade", "Hand To Hand", "Blunt", "Destruction", "Restoration", "Heavy Armor", "Athletics")
    training = advancement.Training({"A": ("Crusader", majors)}, {}, {})
    counts = {"Strength": 1, "Endurance": 3, "Agility": 3, "Willpower": 1}
    stats = dict(
        level=1, class_id="A", attributes=dict.fromkeys(counts, 40), skill_advance_count=5,
        ready_to_level_up=False, attribute_skill_counts=[counts],
    )
    s = SimpleNamespace(saved_stats=stats, training=training, goal=judge.load_goal("field_training"))

    def set_focus(names):
        raw = {"action": {"type": "consult", "topic": "attributes", "query": "focus " + names}}
        raw["why"] = "Choose a focus."
        return session.PlaySession._skill_for(s, v3.validate_reply_v3(raw, clean=True)["action"])()

    result = set_focus("Strength, Endurance, Agility")
    assert "focus_limit" in result and "minor_ranks_needed_at_least" not in result
    assert "Strength needs 7 major ranks" in result["focus_limit"]
    result = set_focus("willpower, Endurance, AGILITY")
    assert result["frames"] == result["steps"] == 0
    assert result["ranks_to_plus_4"] == {"Willpower": 7, "Endurance": 5, "Agility": 5}
    assert result["minor_ranks_needed_at_least"] == 12
    for names in ("Strength, Endurance, Strength", "Blade, Luck, Speed", "Endurance"):
        assert set_focus(names)["outcome"] != "focus_set"
        assert s.training_focus == ("Willpower", "Endurance", "Agility")
    assert stats["skill_advance_count"] == 5 and stats["attribute_skill_counts"] == [counts]
    for invalid in (dict(ready_to_level_up=True), dict(attribute_skill_counts=[counts, counts])):
        view = advancement.training_progress({**stats, **invalid}, None, s.training_focus, training)
        assert "ranks_to_plus_4" not in view and "minor_ranks_needed_at_least" not in view


def test_training_shows_the_next_improvement_even_if_plus_four_is_out_of_reach():
    focus = ("Strength", "Endurance", "Agility")
    saved = dict(
        skill_advance_count=8, ready_to_level_up=False, attributes=dict.fromkeys(focus, 50),
        attribute_skill_counts=[dict.fromkeys(focus, 3)],
    )
    result = advancement.training_progress(saved, focus=focus)
    assert result["ranks_to_next_bonus"] == dict.fromkeys(focus, 2)
    assert result["ranks_to_plus_4"] == dict.fromkeys(focus, 5)
    saved["attribute_skill_counts"] = [dict(Strength=0, Endurance=8, Agility=10)]
    saved["attributes"]["Strength"] = 99
    result = advancement.training_progress(saved, focus=focus)
    assert result["ranks_to_next_bonus"] == {"Endurance": 2}
    for change in (dict(ready_to_level_up=True), dict(attribute_skill_counts=[{}, {}])):
        assert "ranks_to_next_bonus" not in advancement.training_progress({**saved, **change}, focus=focus)


def test_field_training_requires_a_new_earned_level_in_a_physical_checkpoint():
    goal = judge.load_goal("field_training")
    path = Path(session.__file__).parent / "walkthroughs" / goal["walkthrough"]
    guide = walkthrough.Walkthrough(walkthrough.load_plan(path))
    assert "Azzan" not in guide.read("Opportunities")["instruction"]
    assert "Azzan" in guide.read("Anvil Fighters Guild")["instruction"]
    assert "Fighters Guild" not in goal["goal_text"]
    for query in ("Journeyman", "Journeyman advancement", "Fighters Guild advancement"):
        assert "Chorrol" in guide.read(query)["instruction"]
    assert "11 pm" in guide.read("The Unfortunate Shopkeeper")["instruction"]
    for query in ("Unfinished Business", "Fallen Rock Cave", "Brenus Astis", "Maglir"):
        advice = guide.read(query)["instruction"]
        assert "Modryn" in advice and "Maglir" in advice and "appears only after" in advice
    assert "Maglir" not in guide.read("Arena")["instruction"]
    fn = judge.judge_for(goal["id"], goal)
    save = dict(turn=3, actor="harness", phase="checkpoint", action=dict(type="press", key="quicksave"))
    node = dict(node_id="training_t00003", turn=3, advancement={"level": 5})

    def review(turns=None, nodes=None, initial=1, forced=False):
        return fn(
            [save] if turns is None else turns, goal, forced_stop=forced, initial_level=initial,
            nodes=[node] if nodes is None else nodes,
        )

    assert review()["verdict"] == "passed"
    assert review()["checks"]["complete_turn"] == 3
    assert review([dict(save, actor="model")])["verdict"] == "failed"
    almost = dict(node, advancement={"level": 4, "ready_to_level_up": True})
    assert review(nodes=[almost])["verdict"] == "failed"
    assert review(nodes=[dict(node, error="incomplete")])["verdict"] == "failed"
    assert review([save, dict(turn=2, actor="human")])["verdict"] == "failed"
    for kwargs in (dict(initial=None), dict(initial=5), dict(nodes=[]), dict(forced=True)):
        assert review(**kwargs)["verdict"] == "failed"


def test_find_heir_supplies_are_local_advice_before_travel():
    goal = judge.load_goal("find_heir")
    assert "If still at Weynon Priory" in goal["goal_text"]
    assert "Travel via the world map to Kvatch." not in goal["goal_text"]
    path = Path(session.__file__).parent / "walkthroughs" / goal["walkthrough"]
    guide = walkthrough.Walkthrough(walkthrough.load_plan(path))
    arrival = guide.read("Weynon House", reason="arrival")["instruction"]
    assert arrival.index("Assistance") < arrival.index("Jauffre's Chest") < arrival.index("fast travel")
    assert "equip" in arrival and "armor" in arrival and "wait" in arrival
    assert "magicka potions" in arrival and "repair hammer" in arrival
    tower = guide.read("The Blood Feast", reason="arrival")["instruction"]
    assert "Jauffre's Chest" not in tower
    corridors = tower.index("Corridors of Dark Salvation")
    assert tower.index("Rending Halls") < corridors < tower.index("Runed Portal")
    assert "Blood Fountain" in guide.read("Rending Halls", reason="arrival")["instruction"]
    assert "wait" in guide.match_lock("Weynon House", "Jauffre's Chest")["instruction"]
    assert guide.match_lock("Weynon House", "Other Chest") is None
    island = guide.read("Plane of Oblivion", reason="arrival")["instruction"]
    assert "Ilend Vonius" in island and "stay" in island
    assert guide.resolved() == []


def _obs(stages, count, heir, mode=1):
    return {
        "mode": mode,
        "hp": 90,
        "watch": {
            "q0001E724": {"done": stages},
            "q0001E725": {"done": [10] if heir else []},
            "i000250A0": count,
        },
    }


def test_handoff_requires_quest_item_loss_followup_and_return_from_dialogue():
    goal = judge.load_goal("deliver_amulet")
    start = _obs([10, 20], 1, False)
    done = _obs([10, 20, 40, 50, 100], 0, True)

    def check(before, after):
        records = [{"turn": 1, "actor": "model", "before": before, "after": after}]
        return judge.judge_for(goal["id"], goal)(records, goal, forced_stop=False)["verdict"]

    assert check(start, done) == "passed"
    assert check(done, done) == "failed"
    assert check(start, _obs([40], 0, True)) == "failed"
    assert check(start, _obs([50], 0, True)) == "failed"
    assert check(start, _obs([50, 100], 1, True)) == "failed"
    assert check(start, _obs([50, 100], 0, False)) == "failed"
    assert check(start, dict(done, mode=2)) == "failed"
    assert check(start, dict(done, hp=0)) == "failed"
    assert check(start, dict(done, fade_lock=True)) == "failed"


def test_find_heir_needs_a_new_handoff_after_closing_gate():
    goal = judge.load_goal("find_heir")
    assert judge.is_new_game_lineage(goal["id"])

    def state(martin, siege, **extra):
        return dict(
            mode=1,
            hp=40,
            watch={
                "q0001E725": {"done": martin},
                "q000224D8": {"done": siege, "stage": max(siege, default=0)},
            },
            **extra,
        )

    def check(before, after):
        rows = [dict(turn=0, actor="model", before=before, after=after)]
        return judge.judge_success(rows, goal, forced_stop=False)["verdict"]

    approach = state([10, 40], [20])
    gate_closed = state([10, 40], [20, 50])
    handoff = state([10, 40, 50], [20, 50, 90])
    assert check(approach, handoff) == "passed"
    assert check(gate_closed, handoff) == "passed"
    assert check(handoff, handoff) == "failed"
    assert check(approach, gate_closed) == "failed"
    assert check(approach, state([50], [200])) == "failed"
    for invalid in [dict(mode=2), dict(hp=0), dict(fade_lock=True)]:
        assert check(gate_closed, dict(handoff, **invalid)) == "failed"


def test_menu_fade_after_activation_does_not_expose_playable_world():
    fade = dict(mode=1, fade_lock=1, stop_reason="menu_opened")
    assert session.PlaySession._menu_transition(1, "activate", fade)
    assert session.PlaySession._menu_transition(2, "menu_select", dict(mode=1))
    assert not session.PlaySession._menu_transition(1, "consult", fade)
    assert not session.PlaySession._menu_transition(1, "activate", dict(fade, stop_reason="cell_changed"))
    assert not session.PlaySession._menu_transition(1, "activate", dict(fade, fade_lock=0))


@pytest.mark.parametrize("end, expected", [("ready", 1), ("menu", 1), ("blocked", 10), ("dead", 0)])
def test_post_menu_fade_waits_only_for_control_and_does_not_click_notices(end, expected):
    calls = []
    cur = {"mode": 1, "fade_lock": True, "hp": 0 if end == "dead" else 100}

    def execute(action, actor, phase):
        assert action == {"type": "wait", "ms": 100}
        assert (actor, phase) == ("harness", "settle")
        calls.append(action)
        if end == "ready":
            cur.update(fade_lock=False)
        if end == "menu":
            cur.update(mode=2, top_menu=1011)

    fake = SimpleNamespace(cur=cur, execute=execute, _honour_control=lambda: None, _check_wall=lambda: None)
    session.PlaySession._settle_menu_exit(fake)
    assert len(calls) == expected


def test_main_quest_cannot_start_from_seed_or_lose_clean_actions(tmp_path):
    goal = "deliver_amulet"
    assert judge.is_new_game_lineage(goal)
    assert not judge.is_new_game_lineage("go_fish")
    assert session.rules_file(3, goal=goal).name == "driver_clean.txt"
    assert "marker" not in str(v3.reply_schema_v3(clean=judge.is_new_game_lineage(goal)))
    with pytest.raises(ValueError, match="--from-node"):
        session.PlaySession(
            SimpleNamespace(artifacts_root=tmp_path, sandboxes_dir=tmp_path),
            exe_path=tmp_path / "game.exe",
            build={"id": 135},
            driver=SimpleNamespace(name="mock"),
            options=session.PlayOptions(goal=goal, senses=3),
        )
