from types import SimpleNamespace

import pytest

from vibqa.play import codex_driver, progress, protocol, quest_log, session, v3
from vibqa.play.agenda import check_planning_action


def _goal(name="Find supplies", **kwargs):
    return dict(dict(horizon="short", goal=name, difficulty="unknown", reason="No healing left.",
                     need="none", minimum=0), **kwargs)


def _plan(*goals):
    return v3.validate_reply_v3(
        dict(action=dict(type="plan", goals=list(goals)), why="Reassess.", note="Check the inn."), clean=True,
    )["action"]


def _session():
    return SimpleNamespace(
        progress=progress.Progress(), completed_quests=["Old job"], magic=None,
        saved_stats=dict(level=2, skills=dict(Block=17)), training=None,
        cur=dict(mode=1, possessions=dict(items_complete=True, items=[dict(id="0000000F", ft=15, count=32)])),
        quest_catalog={
            1: quest_log.Quest("Lost Sheep", ((10, "Look for tracks."),)),
            2: quest_log.Quest("Old job", ((20, "Done."),)),
        },
        saved_journal=quest_log.SavedJournal(((1, 10, 0), (2, 20, 0)), 2),
        quest_updates=quest_log.Updates(),
    )


def _run(s, action):
    res = session.PlaySession._skill_for(s, action)()
    assert res["frames"] == res["steps"] == 0
    return res


def _read(s):
    return _run(s, dict(type="consult", topic="goals"))


def test_replacing_goals_is_an_explicit_zero_frame_choice_replayed_on_its_branch_only():
    s = _session()
    assert _read(s)["goals"] == []
    action = _plan(_goal(), _goal("Lost Sheep", difficulty="high", need="Block", minimum=40),
                   _goal("Protect the coast", horizon="long", need="healing", minimum=2))
    receipt = _run(s, action)
    assert receipt["outcome"] == "planned"
    rec = dict(action=action, result=dict(go_to=receipt), actor="model", phase="play", seq=None)
    s.progress.remember_visit(rec)
    result = _read(s)
    assert [r["goal"] for r in result["goals"]] == ["Find supplies", "Lost Sheep", "Protect the coast"]
    assert result["goals"][1]["personal_check"] == {"need": "Block", "minimum": 40, "observed": 17,
                                                   "source": "last save", "met": False}
    assert result["goals"][2]["personal_check"]["observed"] == 0
    assert result["journal"] == [dict(title="Lost Sheep", entry="Look for tracks.")]
    assert result["goals"][1]["difficulty"] == "high"  # only the driver's estimate
    assert s.completed_quests == ["Old job"]
    sibling = _session()
    sibling.progress.remember_visit({**rec, "result": {}})
    assert not _read(sibling)["goals"]
    sibling.progress.remember_visit(rec)
    assert _read(sibling) == result
    sibling.progress.remember_visit({**rec, "action": _plan(), "result": dict(go_to=_run(sibling, _plan()))})
    assert not _read(sibling)["goals"] and _read(s)["goals"]


def test_goal_evidence_refreshes_without_judging_the_quest_or_reordering_choices():
    s = _session()
    a = _plan(_goal("Buy goods", need="gold", minimum=45), _goal("Lost Sheep", need="Block", minimum=18))
    s.progress.remember_visit(dict(action=a, result=dict(go_to=_run(s, a)), actor="model", phase="play"))
    assert _read(s)["goals"][0]["personal_check"]["met"] is False
    s.cur["possessions"]["items"][0]["count"] = 45
    s.saved_stats["skills"]["Block"] += 1
    s.quest_updates.pending.add("lost sheep")
    view = _read(s)
    assert all(row["personal_check"]["met"] for row in view["goals"])
    assert view["journal"] == [dict(title="Lost Sheep", pending_checkpoint=True)]
    assert s.completed_quests == ["Old job"]
    s.cur["possessions"]["items_complete"] = False
    s.saved_stats = {}
    assert all("met" not in row["personal_check"] for row in _read(s)["goals"])


def test_unmet_potion_target_is_optional_when_a_heal_spell_is_known(monkeypatch):
    from vibqa.play import belongings

    s = _session()
    a = _plan(_goal("Brew healing", need="healing", minimum=2))
    s.progress.remember_visit(dict(action=a, result=dict(go_to=_run(s, a)), actor="model", phase="play"))
    assert "optional" not in _read(s)["goals"][0]["personal_check"]
    monkeypatch.setattr(belongings, "free_remedies", lambda *_: {"heal_spell": "Heal Minor Wounds"})
    check = _read(s)["goals"][0]["personal_check"]
    assert check["met"] is True and check["met_by"] == "Heal Minor Wounds"
    assert check["observed"] == 0 and "do not shop" in check["optional"]


def test_goal_to_obtain_a_carried_item_is_shown_as_done(monkeypatch):
    from vibqa.play import agenda, belongings

    held = ["Novice Mortar & Pestle", "Gold"]
    assert agenda._goal_item_owned("Obtain a Novice Mortar & Pestle", held) == "Novice Mortar & Pestle"
    assert agenda._goal_item_owned("Brew with the Novice Mortar & Pestle", held) == ""
    assert agenda._goal_item_owned("Buy a Repair Hammer", held) == ""
    s = _session()
    monkeypatch.setattr(belongings, "_rows", lambda *_: [dict(name="Novice Mortar & Pestle")])
    a = _plan(_goal("Obtain a Novice Mortar & Pestle"), _goal("Lost Sheep"))
    s.progress.remember_visit(dict(action=a, result=dict(go_to=_run(s, a)), actor="model", phase="play"))
    first = _read(s)["goals"][0]
    assert first["already_carried"] == "Novice Mortar & Pestle" and "done" in first["hint"]
    assert "already_carried" not in _read(s)["goals"][1]


def test_fast_travel_to_kvatch_is_refused_before_the_level_goal():
    def fake(level, directed=True):
        return SimpleNamespace(saved_stats=dict(level=level),
                               goal=dict(self_directed=directed, success=dict(reach_level=5)))

    early = session.PlaySession._kvatch_too_early(fake(3), "Kvatch")
    assert early["outcome"] == "refused" and "level 5" in early["hint"]
    assert session.PlaySession._kvatch_too_early(fake(3), "Anvil Main Gate") is None
    assert session.PlaySession._kvatch_too_early(fake(5), "Kvatch") is None
    assert session.PlaySession._kvatch_too_early(fake(3, directed=False), "Kvatch") is None


def test_seen_lesson_price_is_shown_against_carried_gold_in_a_survey():
    p = progress.Progress()
    p.contacts.append(dict(key=("0002350C", "0002350E"), name="Lum gro-Baroth", barter=False))
    rec = {
        "model_turn": 5, "frame": "frames/t0005.png", "action": {"type": "menu_select", "option": 4},
        "model_obs_after": {"mode": "menu", "cell": "0002350C", "pos": [0, 0, 0], "hp": 126,
                            "stop_reason": "clicked",
                            "menu": {"kind": "training", "text": ["Block", "Cost: 190", "Your Gold: 12"]}},
    }
    p.observe(rec)
    assert p.lesson_prices["0002350E"] == {"skill": "Block", "cost": 190}
    s = SimpleNamespace(progress=p, lesson_gold_reserve=0, cur={"possessions": {"items_complete": True,
                                                       "items": [{"id": "0000000F", "ft": 15, "count": 12}]}})
    rows = [{"ref": "0002350E", "name": "Lum gro-Baroth"}, {"ref": "00011111", "name": "Other"}]
    quotes = session.PlaySession._lesson_quotes(s, rows)
    assert len(quotes) == 1 and quotes[0]["cost"] == 190 and quotes[0]["gold"] == 12
    assert "Not a lesson for now" in quotes[0]["hint"] and "by use" in quotes[0]["hint"]


def test_fenced_or_wrapped_reply_object_is_recovered():
    reply = {"action": {"type": "survey", "query": "trainer Armorer"}, "why": "Find one."}
    fenced = "\n\n```json\n" + __import__("json").dumps(reply) + "\n```"
    assert session._loads_reply(fenced) == reply
    assert session._loads_reply("Sure: " + __import__("json").dumps(reply) + " done") == reply
    with pytest.raises(ValueError):
        session._loads_reply("I'll look at my carried items first.")
    short = '{"action":{"type":"plan","goals":[{"goal":"Rest"}],"why":"Replan.","note":"At the inn."}'
    repaired = session._loads_reply(short)
    assert repaired == {"action": {"type": "plan", "goals": [{"goal": "Rest"}]}, "why": "Replan.",
                        "note": "At the inn."}
    with pytest.raises(ValueError):
        session._loads_reply('{"action":{"type":"wait"]}')


def test_personal_need_with_zero_minimum_is_kept_as_a_goal_without_a_target():
    goals = _plan(_goal("Keep healing reserves", need="healing", minimum=0))["goals"]
    assert goals[0]["need"] == "none" and goals[0]["minimum"] == 0
    with pytest.raises(protocol.ActionError):
        _plan(_goal("Pick some flowers", need="none", minimum=3))


def test_arena_pit_gate_needs_an_instant_potion_and_full_health(monkeypatch):
    from vibqa.play import belongings

    gates = session.PlaySession.ARENA_PIT_GATES
    gate = "00127671"
    potion = {"name": "Potion of Healing"}

    def fake(ref, hp, has_potion, **more):
        monkeypatch.setattr(belongings, "emergency_potion", lambda *a, **k: potion if has_potion else None)
        s = SimpleNamespace(cur=dict(mode=1, hp=hp, target=dict(ref=ref), **more), peak_hp=126,
                            magic=object(), ARENA_PIT_GATES=gates)
        return session.PlaySession._arena_pit_unready(s)

    assert fake("00091B7E", 126, False)["outcome"] == "refused"
    refused = fake(gate, 126, False)
    assert refused["outcome"] == "refused" and "Restore Health potion" in refused["hint"]
    assert "full health" in fake(gate, 60, True)["hint"]
    assert fake(gate, 126, True) is None
    assert fake("0002C395", 60, False) is None
    # Full is what it is now, not the most it ever was (AI-1166).
    assert fake(gate, 100, True)["outcome"] == "refused"
    assert fake(gate, 100, True, possessions={"max_hp": 100}) is None


def test_walk_to_a_trainer_already_known_unaffordable_is_refused_once(monkeypatch):
    from vibqa.play import belongings

    gold = {"n": 12}
    monkeypatch.setattr(belongings, "gold_count", lambda *_: gold["n"])
    s = SimpleNamespace(
        cur={"possessions": {}}, lesson_gold_reserve=0,
        progress=SimpleNamespace(lesson_prices={"0002350E": {"skill": "Block", "cost": 190}}),
    )
    walk = {"type": "go_to", "ref": "0002350E"}
    refused = session.PlaySession._unaffordable_trainer(s, walk)
    assert refused["outcome"] == "refused" and "190" in refused["hint"] and "12" in refused["hint"]
    assert session.PlaySession._unaffordable_trainer(s, walk) is None  # repeated: needed for something else
    assert session.PlaySession._unaffordable_trainer(s, walk)["outcome"] == "refused"
    assert session.PlaySession._unaffordable_trainer(s, {"type": "go_to", "ref": "00012345"}) is None
    gold["n"] = 200
    assert session.PlaySession._unaffordable_trainer(s, walk) is None


def test_retry_plan_without_goals_keeps_the_current_goals():
    current = [_goal("Finish Canvas the Castle")]
    fake = SimpleNamespace(progress=SimpleNamespace(agenda=SimpleNamespace(goals=current)))
    bare = {"action": {"type": "plan"}, "why": "replan"}
    kept = session.PlaySession._keep_goals(fake, bare)
    assert kept["action"]["goals"] == current and "goals" not in bare["action"]
    assert v3.validate_reply_v3(kept, clean=True)["action"]["goals"][0]["goal"] == "Finish Canvas the Castle"
    other = {"action": {"type": "activate"}, "why": "go"}
    assert session.PlaySession._keep_goals(fake, other) is other
    empty = SimpleNamespace(progress=SimpleNamespace(agenda=SimpleNamespace(goals=[])))
    assert session.PlaySession._keep_goals(empty, bare) is bare


def test_plan_is_clean_only_and_supported_in_structured_model_replies():
    schema = codex_driver.strict_schema(v3.reply_schema_v3(clean=True))
    variants = schema["properties"]["action"]["anyOf"]
    plan, = (v for v in variants if v["properties"]["type"]["enum"] == ["plan"])
    fields = plan["properties"]["goals"]["items"]
    assert fields["additionalProperties"] is False and set(fields["required"]) == set(_goal())
    assert "goals" in plan["required"]
    with pytest.raises(protocol.ActionError):
        v3.validate_reply_v3(dict(action=_plan(_goal()), why="check"))


def test_first_goals_stay_ranked_and_quiet_during_danger():
    s = _session()
    agenda = s.progress.agenda
    view = dict(mode="game")
    assert agenda.summary(s, view, 0)["journal"][0]["title"] == "Lost Sheep"
    assert not agenda.summary(s, view, 1)
    action = _plan(_goal("First"), _goal("Second"), _goal("Lost Sheep", horizon="long"))
    agenda.observe(dict(action=action, result=dict(go_to=_run(s, action)), actor="model", phase="play"))
    card = agenda.summary(s, view, 1)
    assert card["short"]["goal"] == "First" and card["long"]["goal"] == "Lost Sheep"
    assert card["others"] == 1 and "review" not in card
    s.completed_quests.append("Lost Sheep")
    assert "review" in agenda.summary(s, view, 2)
    for danger in (dict(mode="menu"), dict(injury={"missing_hp": 20}), dict(possible_hazards=[{}]),
                   dict(nearby=[dict(hostile=True, dead=False)])):
        assert not agenda.summary(s, {**view, **danger}, 3)
    assert len(_read(s)["goals"]) == 3


def test_recheck_pre_gain_plan_without_rewriting_the_branch_or_hiding_its_goals():
    s = _session()
    agenda = s.progress.agenda
    before = dict(level=2, major_gains_left=1, ranks_to_plus_4=dict(Endurance=1, Willpower=3))
    after = {**before, "ranks_to_plus_4": dict(Endurance=1, Willpower=2)}
    a = _plan(_goal("Finish development", reason="Three ranks left.", need="Block", minimum=18))
    rec = dict(action=a, result=dict(go_to=_run(s, a)), actor="model", phase="play", model_turn=12,
               model_obs=dict(last_checkpoint=before))
    agenda.observe(rec, "prior")

    def card(checkpoint):
        return agenda.summary(s, dict(mode="game", last_checkpoint=checkpoint), 1)

    assert card(before)["short"]["reason"] == "Three ranks left."
    assert "review" not in card({**before, "major_progress_pct_estimate": {"Blade": 78}})
    for changed in (after, {**before, "major_gains_left": 0}, dict(level=3)):
        current = card(changed)
        assert "review" in current and "reason" not in current["short"]
        assert current["short"]["goal"] == "Finish development"
        assert current["short"]["personal_check"]["observed"] == 17
    assert _read(s)["goals"][0]["reason"] == "Three ranks left."
    assert "review" not in card({})
    agenda.observe({**rec, "model_obs": dict(last_checkpoint=after)})
    assert "review" not in card(after)


def test_review_repeated_reads_only_on_the_current_unchanged_short_goal():
    s = _session()
    agenda = s.progress.agenda
    action = _plan(_goal("Lost Sheep"), _goal("Collect payment"), _goal("Explore", horizon="long"))
    rec = dict(action=action, result=dict(go_to=_run(s, action)), actor="model", phase="play", model_turn=0)
    agenda.observe(rec, "prior")
    view = dict(mode="game")

    def act(i, page=1):
        lookup = dict(type="consult", topic="journal", query="history Lost Sheep", page=page)
        result = dict(topic="journal", outcome="read", page=page,
                      quests=[dict(title="Lost Sheep", entries=["Look for tracks."])])
        agenda.observe(dict(rec, model_turn=i, action=lookup, result=dict(go_to=result)), "prior")

    for i in range(3):
        act(i)
    for i in range(3, 30):
        act(i, page=2)
    assert "review" not in agenda.summary(s, view, 0)
    act(30)
    review = agenda.summary(s, view, 0)
    assert review["same_journal_entry"] == {"reads": 4, "decisions_since_first": 30}
    assert review["other_short_goal"] == "Collect payment"
    assert "review" in review and "reason" not in review["short"]
    decision = dict(view, your_plan=review)
    agenda.request_review(s, decision)
    assert decision["planning_turn"]["goals"][1]["goal"] == "Collect payment"
    with pytest.raises(protocol.ActionError, match="plan"):
        check_planning_action(decision, {"action": {"type": "activate"}})
    check_planning_action(decision, {"action": action})
    check_planning_action(view, {"action": {"type": "activate"}})
    check_planning_action(decision, {"action": {"type": "give_up"}})
    for hold in ({"mode": "menu"}, {"pending_checkpoint": True}, {"stalled": "hazard"}):
        normal = dict(view, your_plan=review, **hold)
        agenda.request_review(s, normal)
        assert "planning_turn" not in normal
    assert _read(s)["goals"][0]["reason"] == "No healing left."
    assert not agenda.summary(s, dict(view, injury=True), 1)
    s.quest_updates.pending.add("lost sheep")
    assert "review" not in agenda.summary(s, view, 1)
    s.quest_updates.pending.clear()
    s.quest_catalog[1] = quest_log.Quest("Lost Sheep", ((10, "Look for tracks."), (20, "Return home.")))
    old = s.saved_journal
    s.saved_journal = quest_log.SavedJournal(((1, 20, 0), *old.entries), 1)
    assert "review" not in agenda.summary(s, view, 1)
    s.saved_journal = old
    agenda.observe(rec)
    assert "review" not in agenda.summary(s, view, 1)
    for i in range(5):
        act(i)
    assert "review" not in agenda.summary(s, view, 2)


def test_repeated_check_of_a_lower_priority_quest_prompts_a_concrete_choice(monkeypatch):
    from vibqa.play import opportunities

    s = _session()
    ag = s.progress.agenda
    action = _plan(_goal("Find supplies"), _goal("Lost Sheep"))
    rec = dict(action=action, result=dict(go_to=_run(s, action)), actor="model", phase="play", model_turn=0)
    ag.observe(rec)
    for turn in range(31):
        if turn % 10:
            ag.observe(dict(rec, model_turn=turn, action={"type": "move"}, result={}))
        else:
            read = dict(outcome="read", quests=[dict(title="Lost Sheep", entry="Look for tracks.")])
            ag.observe(dict(rec, action=dict(type="consult", topic="journal", query="Lost Sheep"),
                            model_turn=turn, result=dict(go_to=read)))
    view = dict(mode="game")
    card = ag.summary(s, view, 31)
    assert card["same_journal_entry"]["reads"] == 4 and card["checked_quest"] == "Lost Sheep"
    assert card["short"]["goal"] == "Find supplies" and "reason" in card["short"]
    assert "other_short_goal" not in card
    view["your_plan"] = card
    s.training_focus = ("Agility", "Endurance", "Speed")
    monkeypatch.setattr(opportunities, "field_option", lambda _: {"scouting_option": {"place": "Cave"}})
    ag.request_review(s, view)
    assert view["planning_turn"]["scouting_option"]["place"] == "Cave"
    ag.observe(rec)
    assert "review" not in ag.summary(s, dict(mode="game"), 32)


def test_planning_distinguishes_attempts_at_the_same_object_from_quest_updates():
    s = _session()
    ag = s.progress.agenda
    action = _plan(_goal("Lost Sheep"))
    rec = dict(action=action, result=dict(go_to=_run(s, action)), actor="model", phase="play", model_turn=0)
    ag.observe(rec)

    def read(text):
        result = dict(outcome="read", quests=[dict(title="Lost Sheep", entry=text)])
        ag.observe(dict(rec, action=dict(type="consult", topic="journal", query="Lost Sheep"),
                        result=dict(go_to=result)))

    read("Look for tracks.")
    target = dict(ref="00012345", name="Lever", type="ACTI")
    pick = dict(ref="0x00012345", form_type=18)
    before = dict(seq=4, mode=1, world_frame=23, target=pick, valid=dict(target=True, cell=True, player=True),
                  cell_id="0x00001234")
    after = dict(before, seq=5, world_frame=33, delivered=dict(key_down=1))
    activate = dict(rec, model_obs={"target": target}, action=dict(type="activate"), seq=4, result={},
                    compiled="0 key_down 0x39\n3 key_up 0x39", before=before, after=after)
    for bad in [dict(after=dict(after, mode=2)), dict(after=dict(after, target={})),
                dict(after=dict(after, delivered={})), dict(compiled=""), dict(actor="harness")]:
        ag.observe(dict(activate, **bad))
    for _ in range(2):
        ag.observe(activate)
    ag.observe(rec)  # The model changes its reasons but keeps the task.

    def attempts():
        return ag.summary(s, dict(mode="game"), 1).get("object_attempts")

    assert attempts() == [dict(name="Lever", ref="00012345", inputs=2)]
    s.quest_updates.pending.add("lost sheep")
    assert not attempts()
    s.quest_updates.pending.clear()
    s.quest_catalog[1] = quest_log.Quest("Lost Sheep", ((20, "Return home."),))
    s.saved_journal = quest_log.SavedJournal(((1, 20, 0),), 1)
    assert not attempts()
    read("Return home.")
    assert not attempts()


def test_distant_contact_trigger_keeps_completion_review_and_inherited_goals():
    s = _session()
    s.id = "child"
    action = _plan(_goal("Lost Sheep"), _goal("Find a cure", horizon="long"))
    rec = dict(action=action, result=dict(go_to=_run(s, action)), actor="model", phase="play", model_turn=12)
    agenda = s.progress.agenda
    agenda.observe(rec, "parent")
    s.completed_quests.append("Lost Sheep")
    trigger = dict(type="ACTI", player_trigger=True, distance=293, effect="trap spell")
    view = dict(mode="game", hp=113, max_hp=113, possible_hazards=[trigger])
    assert "review" in agenda.summary(s, view, 38)
    assert view["possible_hazards"] == [trigger]
    for controls in (
        {"last": {"result": {"outcome": "hazard_near"}}},
        {"injury": {"missing_hp": 2}},
        {"possible_hazards": [trigger, {}]},
        *({"possible_hazards": [{**trigger, **change}]} for change in (
            dict(distance=192), dict(distance=None), dict(player_trigger=False),
            dict(proximity_check=300), dict(type="FLOR"), dict(distance=float("inf")),
        )),
    ):
        assert not agenda.summary(s, {**view, **controls}, 39)
    assert agenda.status(s)["source_session"] == "parent"
    assert agenda.status(s)["model_turn"] == 12
    agenda.observe({**rec, "action": _plan(_goal("Find a cure")), "model_turn": 39})
    assert agenda.status(s)["source_session"] == "child"
    assert "review" not in agenda.summary(s, view, 40)
    agenda.observe({**rec, "action": _plan(), "model_turn": 41})
    assert agenda.status(s) is None


def test_goals_paginate_the_branch_journal_even_outside_the_guide():
    s = _session()
    for i in range(3, 8):
        s.quest_catalog[i] = quest_log.Quest(f"Lead {i}", ((10, "Investigate."),))
    s.saved_journal = quest_log.SavedJournal(
        ((1, 10, 0), *s.saved_journal.entries, *((i, 10, 0) for i in range(3, 8))), 2
    )
    assert len(_read(s)["journal"]) == 4 and _read(s)["more"]
    second = _run(s, dict(type="consult", topic="goals", page=2))
    assert [q["title"] for q in second["journal"]] == ["Lead 6", "Lead 7"]
    assert "more" not in second


@pytest.mark.parametrize("bad", [
    [_goal(), _goal("  find  SUPPLIES ")], [_goal(need="Block", minimum=True)],
    [_goal("")], [_goal(need="none", minimum=1)], [_goal(need="Block", minimum=101)],
    [_goal(difficulty="obviously")], [_goal(reason="")], [_goal(confirmed=True)],
    [_goal(need="fame", minimum=4)], [_goal(str(i)) for i in range(7)],
])
def test_invalid_or_unbounded_plans_are_rejected(bad):
    with pytest.raises(protocol.ActionError):
        _plan(*bad)


def test_plan_need_accepts_an_attribute_focus_and_reads_saved_attributes():
    """Models plan around Willpower/Speed/Endurance targets, not only skill names."""
    action = _plan(_goal("Build Willpower toward +4", need="Willpower", minimum=43))
    assert action["goals"][0]["need"] == "Willpower"
    s = _session()
    s.saved_stats["attributes"] = {"Willpower": 39}
    receipt = _run(s, action)
    s.progress.remember_visit(
        dict(action=action, result=dict(go_to=receipt), actor="model", phase="play", seq=None)
    )
    check = _read(s)["goals"][0]["personal_check"]
    assert check == {"need": "Willpower", "minimum": 43, "observed": 39, "source": "last save", "met": False}
    with pytest.raises(protocol.ActionError):
        _plan(_goal("Beyond the cap", need="Willpower", minimum=101))


def test_long_run_without_a_saved_gain_asks_for_a_different_place(monkeypatch):
    from vibqa.play import agenda, opportunities

    s = _session()
    ag = s.progress.agenda
    ag.goals = [dict(_goal(), horizon="short")]
    monkeypatch.setattr(opportunities, "jobs", lambda _s: {"jobs": [
        {"title": "The Arena", "area": "Imperial City Arena", "risk": "A difficult match", "payment": "x"},
    ]})
    saved = dict(level=3, ranks_to_plus_4=dict(Speed=4, Endurance=8))

    def decide(area="Leyawiin", gaps=saved, source="run"):
        ag.observe(dict(actor="model", phase="play", model_turn=1, action=dict(type="wait"),
                        model_obs=dict(last_checkpoint=gaps, place=area, current_area="interior")), source)

    for _ in range(agenda.RUT_DECISIONS + 5):
        decide(source="parent")  # a parent branch's idle stretch does not count for this run

    decide()
    for _ in range(agenda.RUT_DECISIONS - 1):
        decide()
    view = dict(mode="game", nearby=[])
    ag.request_review(s, view)
    assert "planning_turn" not in view
    decide("Fighter's Guild")
    ag.request_review(s, view)
    rut = view["planning_turn"]
    assert rut["rut"]["decisions_without_saved_gain"] == agenda.RUT_DECISIONS
    assert rut["rut"]["places"] == ["Leyawiin", "Fighter's Guild"]
    arena = {"title": "The Arena", "area": "Imperial City Arena", "risk": "A difficult match"}
    assert rut["listed_work"] == [arena]
    hostile = dict(mode="game", nearby=[dict(hostile=True, dead=False)])
    ag.request_review(s, hostile)
    assert "planning_turn" not in hostile
    action = _plan(_goal("Fight in the Arena"))
    s.progress.remember_visit(dict(action=action, result=dict(go_to=_run(s, action)),
                                   actor="model", phase="play", seq=None))
    after = dict(mode="game", nearby=[])
    ag.request_review(s, after)
    assert "planning_turn" not in after
    decide(gaps=dict(level=3, ranks_to_plus_4=dict(Speed=3, Endurance=8)))
    assert ag._since_progress == 0


def test_rut_review_that_keeps_the_same_goal_asks_again_sooner(monkeypatch):
    from vibqa.play import agenda, opportunities

    s = _session()
    ag = s.progress.agenda
    monkeypatch.setattr(opportunities, "jobs", lambda _s: {})
    first = _plan(_goal("Canvas the Castle"))
    s.progress.remember_visit(dict(action=first, result=dict(go_to=_run(s, first)), actor="model",
                                   phase="play", seq=None))
    saved = dict(level=3, ranks_to_plus_4=dict(Speed=4))

    def decide():
        ag.observe(dict(actor="model", phase="play", model_turn=1, action=dict(type="wait"),
                        model_obs=dict(last_checkpoint=saved, place="Castle Chorrol")), "run")

    for _ in range(agenda.RUT_DECISIONS + 1):
        decide()
    view = dict(mode="game", nearby=[])
    ag.request_review(s, view)
    assert "kept_after_last_review" not in view["planning_turn"]
    same = _plan(_goal("Canvas the Castle"))
    s.progress.remember_visit(dict(action=same, result=dict(go_to=_run(s, same)), actor="model",
                                   phase="play", seq=None))
    assert ag._since_progress == agenda.RUT_DECISIONS - agenda.RUT_RECHECK
    for _ in range(agenda.RUT_RECHECK):
        decide()
    again = dict(mode="game", nearby=[])
    ag.request_review(s, again)
    assert "Canvas the Castle" in again["planning_turn"]["kept_after_last_review"]


def test_a_long_plan_reason_is_trimmed_at_a_word_and_a_stray_page_key_is_dropped():
    """AI-297: DeepSeek v15cv ended driver_invalid on plan reasons over 120 characters and a `page` key."""
    long = "Gear up, recover, heal fully, brew five potions, repair the mace and shield, then rescue the " \
           "trapped survivor inside the Oblivion Gate at Kvatch."
    row = _plan(_goal(reason=long))["goals"][0]
    assert len(row["reason"]) <= 120 and long.startswith(row["reason"]) and not row["reason"].endswith(" ")
    reply = v3.validate_reply_v3(
        dict(action=dict(type="plan", goals=[_goal()], page=1), why="Restate goals"), clean=True,
    )
    assert "page" not in reply["action"]


def _campaign(*goals, source=None):
    """Shara's campaign, just after planning."""
    s = _session()
    s.id, s.goal = "nat_x", {"success": {"reach_level": 5}}
    s.saved_stats = dict(level=1, skills={}, attributes={"Endurance": 65}, faction_ranks={},
                         attribute_skill_counts=[{"Endurance": 4}])
    action = _plan(*goals)
    s.progress.remember_visit(dict(action=action, result=dict(go_to=_run(s, action)), actor="model",
                                   phase="play", seq=None), source_session=source)
    return s


def test_an_attribute_goal_counts_gains_this_level_not_the_attribute():
    # Shara planned 6 more Endurance gains. Her 65 Endurance passed as "at least 6".
    s = _campaign(_goal("Full Endurance bonus", need="Endurance", minimum=6))
    check = s.progress.agenda._rows(s)[0]["personal_check"]
    assert (check["observed"], check["minimum"], check["met"]) == (4, 10, False)
    s.saved_stats["attribute_skill_counts"] = [{"Endurance": 10}]
    assert s.progress.agenda._rows(s)[0]["personal_check"]["met"] is True
