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
