from types import SimpleNamespace

import pytest

from vibqa.play import advancement, apparel, focus_options


@pytest.fixture
def session():
    majors = ("Restoration", "Athletics", "Blade", "Destruction", "Blunt", "Hand To Hand", "Heavy Armor")
    skills = dict.fromkeys(advancement.SKILL_NAMES, 10)
    training = advancement.Training(
        classes={"C": ("Crusader", majors)},
        gear={"00000010": "Light Armor", "00000011": "Blade"},
        schools={"RSHE": "Restoration"},
        use_settings={"ftrainingcostmult": 10},
    )
    spells = {"00000012": {"name": "Heal Wounds", "kind": "spell", "effects": [{"code": "RSHE"}]}}
    return SimpleNamespace(
        training=training,
        lesson_gold_reserve=0,
        training_focus=("Intelligence", "Speed", "Endurance"),
        saved_stats={
            "class_id": "C",
            "level": 2,
            "skills": skills,
            "attributes": dict.fromkeys(advancement._GOVERNED_SKILLS, 40),
            "attribute_skill_counts": [dict.fromkeys(advancement._GOVERNED_SKILLS, 0)],
            "skill_advance_count": 0,
            "ready_to_level_up": False,
        },
        magic=SimpleNamespace(describe=lambda fid: spells.get(fid, {}), mortars=set()),
        world=SimpleNamespace(providers={}),
        apparel=apparel.Catalog({"00000010": apparel.Piece("Fur Shield", 1 << 13, 3, 4, False)}),
        name_of=lambda ref, base: {"00000010": "Fur Shield", "00000011": "Sword"}.get(base),
        cur={
            "pos": [0, 0, 0],
            "possessions": {
                "items": [
                    dict(id="10", ft=20, count=1, equipped=True),
                    dict(id="11", ft=33, count=1, equipped=True),
                    dict(id="0F", ft=27, count=54),
                ],
                "items_complete": True,
                "spells": [dict(id="12")],
                "spells_complete": True,
            },
        },
    )


def test_focus_tradeoffs_keep_the_minor_budget_and_current_focus(session, monkeypatch):
    monkeypatch.setattr(
        advancement.Training, "rank_progress", lambda self, save, skill: 99 if skill == "Alchemy" else 0,
    )
    result = focus_options.compare(session)
    current = result["current"]
    assert current["focus"] == ["Intelligence", "Speed", "Endurance"]
    assert current["ranks_to_plus_4"] == {"Intelligence": 8, "Speed": 8, "Endurance": 8}
    assert current["minor_ranks_needed_at_least"] == 14
    assert current["minor_ranks_required_by_attribute"] == {"Intelligence": 8}
    assert current["no_minor_work_identified"] == ["Intelligence"]
    assert current["minor_work"] == {"Speed": ["Light Armor"], "Endurance": ["Block"]}
    assert "Blade" in current["major_work_outside_remaining_goals"]
    assert result["work_sources"]["Block"] == {"guard_with": "Fur Shield"}
    assert "Alchemy" not in result["work_sources"]
    assert len(result["options"]) == 3
    assert {"Endurance", "Speed", "Agility"} == set(result["options"][0]["focus"])
    assert result["options"][0]["minor_ranks_needed_at_least"] == 14
    assert result["options"][0]["minor_ranks_required_by_attribute"] == {"Agility": 8}
    assert "Intelligence" not in result["options"][0]["focus"]
    assert session.training_focus == ("Intelligence", "Speed", "Endurance")


def test_compare_distinguishes_prior_minor_gains_from_present_access(session):
    from vibqa.play import opportunities

    def history(training, skill):
        return {
            "Armorer": {"repairing damaged gear": dict(ranks_gained=2, intervals=3, with_progress=3)},
            "Alchemy": {"brewing": dict(ranks_gained=3, intervals=4, with_progress=3)},
            "Block": {"guarding in combat": dict(ranks_gained=0, intervals=4, with_progress=2)},
            "Blade": {"paid lessons": dict(ranks_gained=1, intervals=1, with_progress=1)},
        }.get(skill, {})

    session.progress = SimpleNamespace(practice=SimpleNamespace(history=history, recent_fight=lambda: {}))
    result = opportunities.query(session, "compare")
    assert result["current"]["no_minor_work_identified"] == ["Intelligence"]
    assert "Alchemy" not in result["work_sources"]
    methods = result["prior_minor_work"]
    assert [m["skill"] for m in methods] == ["Alchemy", "Armorer"]
    assert methods[0] == dict(skill="Alchemy", attribute="Intelligence", activity="brewing",
                              saved_ranks=3, intervals=4, current_source=False)
    assert "prior_minor_work" not in opportunities.query(session, "Speed")
    session.saved_stats["attribute_skill_counts"][0]["Intelligence"] = 8
    assert all(m["skill"] != "Alchemy" for m in opportunities.query(session, "compare")["prior_minor_work"])


def test_repair_menu_compares_personal_upkeep_only_for_active_minor_goal(session, monkeypatch):
    from vibqa.play import opportunities

    session.saved_wear = {"00000010": 40}
    session.training.durability["00000010"] = ("ARMO", "Shield", 75, False)
    purse = session.cur["possessions"]
    purse["items"][0]["id"] = "00000010"
    session.progress = SimpleNamespace(affordable_quote=lambda *a: dict(item="Repair Hammer", gold_each=18))
    monkeypatch.setattr(advancement.Training, "rank_progress", lambda *a: 85)
    options = [dict(label="Repair"), dict(label="Barter")]
    dialogue = dict(kind="dialogue", options=options)
    service = dict(kind="item_selection", repair_service=dict(gold=54, personal_practice=False))
    prompt = dict(kind="message", text=["Repair all items for 14 gold?"], options=[])

    def read(menu):
        return opportunities.repair_choice(session, session.cur, menu)

    assert read(dialogue)["barter_here"] is True
    assert read(service)["personal"]["previous_offer"]["gold_after_one"] == 36
    before = read(prompt)
    assert before["rank_progress_pct_estimate"] == 85 and before["gold_after_service"] == 40
    assert not read(dict(prompt, text=["Buy Repair Hammer for 18 gold?"]))
    assert not read(dict(service, repair_service=None, repair_hammers=1))
    assert not read(dict(dialogue, options=[dict(label="Rumors")]))
    purse["items"].append(dict(id="0000000C", count=1, ft=27))
    assert read(dialogue)["personal"]["repair_hammers"] == 1
    session._progress_event = "gold_spent"
    assert not read(dialogue)
    session._progress_event = None
    session.saved_stats["attribute_skill_counts"][0]["Endurance"] = 8
    assert not read(dialogue)


def test_explicit_maintenance_is_conditional_on_the_last_verified_save(session):
    from vibqa.play import opportunities

    session.saved_wear = {"00000010": 40}
    session.training.durability["00000010"] = ("ARMO", "Shield", 75, False)
    session.cur["possessions"]["items"][0]["id"] = "00000010"
    record = dict(intervals=3, with_progress=3, ranks_gained=2)
    session.progress = SimpleNamespace(practice=SimpleNamespace(
        history=lambda *a: {"repairing damaged gear": record}, recent_fight=lambda: {},
    ))
    plan = {"minor_skills_for_focus": {"Endurance": ["Armorer"]}}

    def method():
        return opportunities.prior_practice(session, plan)["methods"][0]

    assert method()["maintenance"]["repair_hammers"] == 0
    result = focus_options.compare(session)
    assert result["tool_leads"]["Armorer"]["worn_at_save"][0]["condition_pct"] == 53
    assert "Armorer" not in result["work_sources"]
    session._progress_event = "repair_attempt"
    assert "maintenance" not in method()
    assert "tool_leads" not in focus_options.compare(session)


def test_tool_leads_respect_inventory_and_remain_conditional(session):
    purse = session.cur["possessions"]
    purse["items"] += [dict(id="0C", ft=27, count=2), dict(id="0A", ft=27, count=9)]
    result = focus_options.compare(session)
    assert result["tool_leads"]["Armorer"]["repair_hammers"] == 2
    assert result["tool_leads"]["Security"]["lockpicks"] == 9
    assert result["tool_leads"]["Security"]["survey"] == "locks"
    assert not {"Armorer", "Security"} & result["work_sources"].keys()
    purse["items_complete"] = False
    assert "tool_leads" not in focus_options.compare(session)
    purse["items_complete"] = True
    purse["items"][-1]["count"] = 0
    session.saved_stats["skills"]["Armorer"] = 100
    assert "tool_leads" not in focus_options.compare(session)


def test_a_focus_can_combine_ranks_from_multiple_skills(session):
    ranks = session.saved_stats["skills"]
    ranks.update({"Armorer": 96, "Block": 97, "Heavy Armor": 99})
    current = focus_options.compare(session)["current"]
    assert current["major_ranks_reserved"] == {"Endurance": 1}
    assert current["ranks_to_plus_4"]["Endurance"] == 8
    assert "limit" not in current
    session.saved_stats["skill_advance_count"] = 9
    ranks.update({"Alchemy": 98, "Conjuration": 97, "Mysticism": 98})
    assert "Intelligence" in focus_options.compare(session)["current"]["limit"]


def test_reservations_reduce_possible_major_gains_for_other_attributes(session):
    session.training_focus = ("Strength", "Speed", "Endurance")
    saved = session.saved_stats
    saved["skill_advance_count"] = 3
    saved["attribute_skill_counts"][0]["Strength"] = 2
    current = focus_options.compare(session)["current"]
    assert current["major_ranks_reserved"] == {"Strength": 6}
    assert current["minor_ranks_required_by_attribute"] == {"Speed": 7, "Endurance": 7}
    assert "ranks_lacking_work" not in current
    # Without worn light gear, Athletics could supply only one more useful
    # rank in this plan, even with plenty of room on its individual skill bar.
    session.cur["possessions"]["items"][0]["equipped"] = False
    current = focus_options.compare(session)["current"]
    assert current["ranks_lacking_work"] == 7
    saved["skills"]["Block"] = 99
    assert focus_options.compare(session)["current"]["ranks_lacking_work"] == 14


def test_comparison_counts_shared_budget_once_and_orders_plans_by_uncovered_gains(session):
    session.saved_stats["skill_advance_count"] = 6
    session.cur["possessions"]["items"][0]["equipped"] = False
    result = focus_options.compare(session)
    # Intelligence lacks a source for eight, Speed lacks four beyond Athletics.
    assert result["current"]["ranks_lacking_work"] == 12
    assert result["options"][0]["ranks_lacking_work"] == 4
    session.cur["possessions"]["items"][0]["equipped"] = True
    assert "ranks_lacking_work" not in focus_options.compare(session)["options"][0]


def test_only_near_competing_majors_can_exhaust_the_plan_margin(session, monkeypatch):
    saved = session.saved_stats
    saved["attribute_skill_counts"][0]["Strength"] = 2
    saved["skill_advance_count"] = 3
    estimates = {"Blade": 98, "Heavy Armor": 93, "Athletics": 95, "Block": 91}
    monkeypatch.setattr(advancement.Training, "rank_progress", lambda self, save, skill: estimates.get(skill))

    def progress():
        return advancement.training_progress(
            saved, focus=("Strength", "Endurance", "Agility"), training=session.training,
        )

    assert progress()["major_pressure"] == {
        "available_outside_reservations": 1,
        "competing_skills_pct_estimate": {"Athletics": 95, "Heavy Armor": 93},
        "if_each_gains_one": "focus impossible",
    }
    assert "focus_limit" not in progress()
    estimates.pop("Heavy Armor")
    assert progress()["major_pressure"]["if_each_gains_one"] == "no margin"
    estimates["Athletics"] = 79
    assert "major_pressure" not in progress()
    saved["skill_advance_count"] = 5
    assert "focus_limit" in progress() and "major_pressure" not in progress()


def test_already_earned_bonus_is_more_useful_than_another_source_to_start(session):
    session.saved_stats["attribute_skill_counts"][0]["Personality"] = 8
    assert "Personality" in focus_options.compare(session)["options"][0]["focus"]


def test_partial_inventory_proves_presence_only_and_cannot_fund_a_lesson(session):
    session.cur["possessions"]["items"][-1]["count"] = 100
    session.world.providers["000000A0"] = {"base": "000000B0", "offers": ["Trainer Alchemy"]}
    session.cur["nearby"] = [dict(ft=35, ref="A0", base="B0", pos=[3, 4, 0], dead=0, hostile=0)]
    complete = focus_options.compare(session)
    assert complete["gold"] == 100
    assert complete["current"]["possible_one_rank_leads"]["Intelligence"]["lesson_gold_estimate"] == 100

    session.cur["possessions"]["items_complete"] = False
    partial = focus_options.compare(session)
    assert "gold" not in partial
    assert "possible_one_rank_leads" not in partial["current"]
    assert partial["work_sources"]["Block"] == complete["work_sources"]["Block"]


@pytest.mark.parametrize("invalid", [
    {"class_id": "unknown"},
    {"skills": {}},
    {"attributes": {}},
    {"ready_to_level_up": True, "skill_advance_count": 10},
    {"attribute_skill_counts": [{}, {}]},
])
def test_requires_a_verified_open_window(session, invalid):
    session.saved_stats.update(invalid)
    assert focus_options.compare(session) == {}
