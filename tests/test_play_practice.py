"""Only actual activities bracketed by earned saves can reinforce a strategy."""

from pathlib import Path

import pytest

from vibqa.play import advancement, practice


@pytest.fixture
def history(monkeypatch):
    samples = {}
    gold_samples = {}
    lessons = practice.Practice()
    training = advancement.Training({}, {}, {}, books={"A": "Block", "B": "Block"})
    monkeypatch.setattr(advancement, "snapshot", samples.__getitem__)

    def gold_count(path, base):
        assert base == "0000000F"
        if path not in gold_samples:
            raise ValueError("unreadable inventory")
        return gold_samples[path]

    monkeypatch.setattr(practice, "inventory_count", gold_count)

    def save(*, level=1, rank=10, usage=0, base="C", skill="Block", gold=None):
        path = Path(f"test-{len(samples)}")
        ranks = dict.fromkeys(advancement.SKILL_NAMES, 10)
        ranks[skill] = rank
        samples[path] = dict(level=level, class_id=base, skills=ranks, skill_usage={skill: usage})
        if gold is not None:
            gold_samples[path] = gold
        lessons.checkpoint(path)

    return lessons, training, save


def test_progress_between_saves_partial_credit_decay_and_relearning(history):
    p, training, save = history
    attempted = dict(action={"type": "attack"}, result={"go_to": {"block_attempts": 2}})

    def learned():
        return p.history(training, "Block")

    p.observe(attempted)
    save()
    p.observe(dict(action={"type": "attack"}, note="Successful block"))
    save(usage=1)
    assert not learned()
    p.observe(attempted)
    p.observe(attempted)
    assert not learned()
    save(usage=2)
    assert learned()["guarding in combat"] == dict(intervals=1, with_progress=1, ranks_gained=0)
    p.observe(attempted)
    save(rank=11)
    p.observe(attempted)
    save(rank=11)
    assert learned()["guarding in combat"] == dict(intervals=3, with_progress=2, ranks_gained=1)
    p.observe(attempted)
    save(rank=11)
    assert not learned()
    p.observe(attempted)
    save(rank=12)
    assert learned()["guarding in combat"]["ranks_gained"] == 2
    assert not p.history(training, "Blade")


def test_reading_needs_the_matching_rank_without_interleaved_work(history):
    p, training, save = history
    save()
    p.observe({}, "A")
    save(skill="Sneak", rank=11)
    assert not p.history(training, "Block")
    save()
    p.observe({}, "B")
    p.observe(dict(action={"type": "attack"}, result={"go_to": {"block_attempts": 1}}))
    save(rank=11)
    assert not p.history(training, "Block")
    p.observe({}, "B")
    save(rank=12)
    assert p.history(training, "Block")["reading skill books"]["ranks_gained"] == 1


def test_scouting_needs_sneak_and_measured_movement(history):
    p, training, save = history
    save(skill="Sneak")
    action = dict(
        action={"type": "go_to"}, model_obs={"body": {"sneaking": True}},
        model_obs_after={"last": {"moved": None}},
    )
    p.observe(action)
    save(skill="Sneak", usage=1)
    assert not p.history(training, "Sneak")
    action["model_obs_after"]["last"]["moved"] = 180
    p.observe(action)
    save(skill="Sneak", usage=2)
    assert p.history(training, "Sneak")["scouting in sneak mode"]["with_progress"] == 1


def test_completed_persuasion_only_learns_speechcraft_from_earned_saves(history):
    p, training, save = history
    save(skill="Speechcraft")
    step = dict(outcome="clicked", persuasion_round=dict(start=43, end=52, net=9))
    rec = dict(
        action={"type": "menu_select", "option": 0}, result={"go_to": step},
        model_obs={"menu": {"kind": "persuasion", "options": [dict(i=0, label="Boast", reaction="loves")]}},
    )
    p.observe(rec)
    save(skill="Speechcraft")
    assert not p.history(training, "Speechcraft")
    p.observe(dict(rec, action={"type": "menu_select", "option": 1}))
    save(skill="Speechcraft", rank=11)
    assert not p.history(training, "Speechcraft")
    p.observe(rec)
    save(skill="Speechcraft", rank=12)
    assert p.history(training, "Speechcraft")["persuading a contact"]["ranks_gained"] == 1


def test_lock_attempt_cost_is_measured_separately_from_saved_progress(history):
    p, training, save = history
    save(skill="Security")
    step = dict(outcome="clicked")
    rec = dict(
        action={"type": "menu_select", "option": 1}, result={"go_to": step},
        model_obs={"menu": {"kind": "lockpick", "options": [dict(i=1, label="Auto Attempt")]}},
    )
    p.observe(rec)
    save(skill="Security", rank=11)
    assert not p.history(training, "Security")
    step["inventory_change"] = dict(items=[{"id": "0000000A", "delta": -1}])
    p.observe(rec)
    p.observe(rec)
    assert not p.history(training, "Security")
    save(skill="Security", rank=12)
    evidence = p.history(training, "Security")["opening locks"]
    assert evidence["lockpicks_spent"]["total"] == 2 and evidence["ranks_gained"] == 1


def test_paid_lesson_needs_payment_matching_class_and_level(history):
    p, training, save = history
    result = {"outcome": "clicked"}
    lesson = dict(
        action={"type": "menu_select", "option": 0},
        result={"go_to": result},
        model_obs={"menu": {"kind": "training", "text": ["Block"],
                            "options": [dict(i=0, label="Training")]}},
    )
    save()
    p.observe(lesson)
    save(rank=11)
    result["inventory_change"] = {"items": [{"id": "0000000F", "delta": -110}]}
    p.observe(lesson)
    save(rank=12, level=2)
    p.observe(lesson)
    save(rank=13, level=2, base="D")
    assert not p.history(training, "Block")
    p.observe(lesson)
    save(rank=14, level=2, base="D")
    assert p.history(training, "Block")["paid lessons"]["ranks_gained"] == 1


@pytest.mark.parametrize("service", [{"text": ["Repair all", "Repair"], "repair_hammers": 2},
                                     {"text": ["Repair"], "repair_service": {"gold": 2}}])
def test_smith_never_trains_personal_repair_even_replaying_an_old_menu(history, service):
    p, training, save = history
    save(skill="Armorer")
    p.observe(dict(
        action=dict(type="menu_select", option=0), result={"go_to": {"outcome": "clicked"}},
        model_obs=dict(menu=dict(kind="item_selection", options=[dict(i=0, stats={"condition": 75})],
                                 **service)),
    ))
    save(skill="Armorer", rank=12)
    assert not p.history(training, "Armorer")


@pytest.mark.parametrize(("kind", "label", "skill"), [
    ("item_selection", "Worn boots", "Armorer"), ("alchemy", "Create", "Alchemy"),
])
def test_maintenance_and_brewing_need_an_observed_selection(history, kind, label, skill):
    p, training, save = history
    save(skill=skill)
    row = dict(i=0, label=label, stats={"condition": 50})
    menu = dict(kind=kind, text=["Repair"] if kind == "item_selection" else [], options=[row])
    result = dict(outcome="clicked", inventory_change={"items": [dict(delta=-1)]})
    rec = dict(
        action={"type": "menu_select", "option": 0}, result={"go_to": result}, model_obs={"menu": menu}
    )
    p.observe(dict(rec, action={"type": "menu_select", "option": 2}))
    save(skill=skill, rank=11)
    assert not p.history(training, skill)
    p.observe(rec)
    save(skill=skill, rank=12)
    assert next(iter(p.history(training, skill).values()))["ranks_gained"] == 1


def test_practice_reports_whole_interval_decisions_and_net_gold(history):
    p, training, save = history
    attempted = dict(action={"type": "attack"}, result={"go_to": {"block_attempts": 2}})
    save(gold=150)
    p.observe(dict(actor="model", model_turn=8, action={"type": "consult"}))
    p.observe(dict(attempted, actor="model", model_turn=9))
    p.observe(dict(actor="model", model_turn=10, action={"type": "travel"}))
    save(rank=11, gold=120)
    p.observe(dict(attempted, actor="model", model_turn=11))
    save(rank=11, usage=2, gold=140)
    p.observe(dict(attempted, actor="model", model_turn=12))
    save(rank=12)  # Unknown inventory is distinct from a zero net delta.
    assert p.history(training, "Block")["guarding in combat"] == {
        "intervals": 3, "with_progress": 3, "ranks_gained": 2,
        "model_decisions_between_saves": {"measured_intervals": 3, "unknown_intervals": 0, "total": 5},
        "net_gold_between_saves": {"measured_intervals": 2, "unknown_intervals": 1, "total": -10},
    }


def test_unreliable_decisions_and_mixed_work_do_not_claim_metrics(history):
    p, training, save = history
    attempted = dict(action={"type": "attack"}, result={"go_to": {"block_attempts": 2}})
    save(gold=10)
    p.observe(dict(attempted, actor="model", model_turn=5))
    p.observe(dict(actor="model", model_turn=7, action={"type": "consult"}))
    save(rank=11, gold=10)
    p.observe(dict(attempted, actor="model", model_turn=8))
    p.observe(dict(actor="model", model_turn=9, action={"type": "go_to"},
                   model_obs={"body": {"sneaking": True}}, model_obs_after={"last": {"moved": 300}}))
    save(rank=12, gold=18)
    p.observe(dict(attempted, actor="model", model_turn=10))
    save(level=2, rank=13, gold=20)
    assert p.history(training, "Block")["guarding in combat"] == {
        "intervals": 2, "with_progress": 2, "ranks_gained": 2,
        "net_gold_between_saves": {"measured_intervals": 1, "unknown_intervals": 1, "total": 0},
    }


def test_book_history_can_include_measured_interval_costs(history):
    p, training, save = history
    save(gold=12)
    p.observe(dict(actor="model", model_turn=0), "A")
    save(rank=11, gold=12)
    assert p.history(training, "Block")["reading skill books"] == {
        "intervals": 1, "with_progress": 1, "ranks_gained": 1,
        "model_decisions_between_saves": {"measured_intervals": 1, "unknown_intervals": 0, "total": 1},
        "net_gold_between_saves": {"measured_intervals": 1, "unknown_intervals": 0, "total": 0},
    }


def _fight(turn, dead, ref="000000AB"):
    def sight(dead, hp):
        return {"pos": [0, 0, 0], "hp": hp, "possessions": {"max_hp": 100},
                "nearby": [dict(ref=ref, ft=36, dead=dead, hostile=1 - dead, pos=[50, 0, 0])]}

    return dict(actor="model", model_turn=turn, action=dict(type="attack", ref=ref),
                before=sight(0, 75), after=sight(dead, 90),
                result={"go_to": dict(outcome="killed", swings=2, care={"hp_before": 15.0})})


@pytest.mark.parametrize("fault", [
    "immediate", "delayed", "wrong_spell", "expired", "unselected", "incomplete", "already_active",
    "no_change", "no_effect", "changed_cell", "late", "next_save", "exterior", "interior",
])
def test_protection_requires_matching_new_effect_and_saved_progress(history, fault):
    p, training, save = history
    save(skill="Alteration")
    effect = dict(code="SHLD", state="timed", active=True, spell_id="000000AC", remaining_s=15)
    book = dict(selected_spell="000000AC", effects_complete=True, effects_valid=True, effects=[])
    offer = dict(action="protect", skill="Alteration", id="000000AC", spell="Barrier")
    raw = dict(cell_id="00000ABC", possessions=book)
    cast = dict(actor="model", action=dict(type="protect"), model_turn=1, before=raw,
                after=raw, model_obs=dict(protection=offer),
                result=dict(go_to=dict(outcome="cast_unconfirmed", spell="Barrier", cost=13)))
    after = dict(raw, possessions=dict(book, effects=[effect]))
    if fault == "immediate":
        cast["after"] = after
        cast["result"]["go_to"]["outcome"] = "protected"
    elif fault == "already_active":
        cast["before"] = after
    elif fault == "wrong_spell":
        effect["spell_id"] = "000000AD"
    elif fault == "expired":
        effect["active"] = False
    elif fault == "incomplete":
        after["possessions"]["effects_complete"] = False
    elif fault == "unselected":
        cast["after"] = dict(raw, possessions=dict(book, selected_spell="000000AD"))
    elif fault == "changed_cell":
        after["cell_id"] = "00000012"
    elif fault in ("exterior", "interior"):
        raw["cflags"] = 18
        after.update(cell_id="00000012", cflags=18 if fault == "exterior" else 1)
    elif fault == "no_effect":
        after = raw
    p.observe(cast)
    if fault == "next_save":
        save(skill="Alteration")
    p.observe(dict(actor="model", model_turn=2, action=dict(type="menu_select"), before=raw, after=raw))
    p.observe(dict(actor="model", model_turn=4 if fault == "late" else 3,
                   action=dict(type="attack"), before=raw, after=after))
    assert not p.history(training, "Alteration")
    save(skill="Alteration", rank=10 if fault == "no_change" else 11)
    found = p.history(training, "Alteration")
    observed = fault in ("immediate", "delayed", "exterior", "no_change")
    assert p.shield_cost("000000AC") == (13 if observed else None)
    assert p.shield_cost("000000AD") is None
    if fault in ("immediate", "delayed", "exterior"):
        assert found["casting a protective spell"]["ranks_gained"] == 1
    else:
        assert not found


def test_prior_combat_summary_shows_whole_saved_interval_and_risk(history):
    p, _, save = history
    save()
    rejected = _fight(1, 0, "000000AC")
    rejected["result"]["go_to"] = {"outcome": "unconfirmed_hostile", "swings": 0}
    p.observe(rejected)
    p.observe(_fight(2, 0))
    p.observe(_fight(3, 1))
    assert not p.recent_fight()
    save(skill="Light Armor", rank=13)
    assert p.recent_fight() == {
        "level": 1, "observed_hostile_defeated": "000000AB", "decisions_between_saves": 3,
        "lowest_observed_hp_pct": 15, "ranks_between_saves": {"Light Armor": 3},
    }
    p.observe(_fight(4, 1))
    save(skill="Light Armor", rank=13)
    assert p.recent_fight()["ranks_between_saves"] == {}


@pytest.mark.parametrize("fault", ["friendly", "not_dead", "other", "gap", "new_level", "missing_hp"])
def test_unverified_fight_cannot_be_advertised_as_a_success(history, fault):
    p, _, save = history
    save()
    rec = _fight(1, int(fault != "not_dead"))
    if fault == "friendly":
        rec["before"]["nearby"][0]["hostile"] = 0
    if fault == "other":
        rec["after"]["nearby"][0]["ref"] = "000000AC"
    if fault == "missing_hp":
        rec["before"]["possessions"].clear()
        rec["after"]["possessions"].clear()
    p.observe(rec)
    if fault == "gap":
        p.observe(_fight(3, 1))
    save(rank=12, level=2 if fault == "new_level" else 1)
    assert not p.recent_fight()
