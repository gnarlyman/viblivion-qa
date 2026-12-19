"""AI-261: paid lessons are for a rich character. Below the gold reserve, skills rise by use."""

from types import SimpleNamespace

from vibqa.play import belongings, opportunities, quest_log, session


def _player(gold=None, **kw):
    s = SimpleNamespace(
        cur={"cell_id": "000000A0", "possessions": {}},
        quest_catalog={2: quest_log.Quest("The Arena", ((20, "I am now a combatant."),))},
        saved_journal=quest_log.SavedJournal(((2, 20, 0),), 1), completed_quests=[], **kw,
    )
    return s


def _menu(cost, gold):
    return {"kind": "training", "text": ["Block", f"Cost: {cost}", f"Your Gold: {gold}"],
            "options": [{"i": 0, "label": "Training"}, {"i": 1, "label": "Exit"}]}


def test_the_default_reserve_is_a_few_thousand_gold_kept_after_paying():
    s = _player()
    assert opportunities.lesson_reserve(s) == opportunities.LESSON_GOLD_RESERVE == 3000
    assert not opportunities.lesson_ok(s, 3100, 210)
    assert opportunities.lesson_ok(s, 3210, 210)
    assert not opportunities.lesson_ok(s, None, 10)  # unknown purse never funds a lesson
    assert opportunities.lesson_ok(_player(lesson_gold_reserve=0), None, 10)


def test_buying_a_lesson_below_the_reserve_is_refused_with_free_practice_in_its_place():
    s = _player()
    s._shown_menu = _menu(210, 250)
    refused = session.PlaySession._lesson_below_reserve(s, {"type": "menu_select", "option": 0})
    assert refused["outcome"] == "refused" and "3000" in refused["hint"]
    assert refused["free_practice"]["skill"] == "Block" and refused["free_practice"]["your_jobs"]
    assert session.PlaySession._lesson_below_reserve(s, {"type": "menu_select", "option": 1}) is None
    s._shown_menu = _menu(210, 3300)
    assert session.PlaySession._lesson_below_reserve(s, {"type": "menu_select", "option": 0}) is None
    s._shown_menu = {"kind": "dialogue", "text": ["Lum"], "options": [{"i": 0, "label": "Training"}]}
    assert session.PlaySession._lesson_below_reserve(s, {"type": "menu_select", "option": 0}) is None


def test_the_open_trainer_menu_says_the_lesson_is_held_back():
    lead = opportunities.lesson_alternative(_player(), _menu(210, 250))
    assert lead["lesson_allowed"] is False and lead["keep_in_reserve"] == 3000
    assert "refused" in lead["check"] and lead["how"] in lead["check"]
    assert "lesson_allowed" not in opportunities.lesson_alternative(_player(), _menu(210, 3300))


def test_a_known_price_below_the_reserve_refuses_the_walk_even_when_affordable(monkeypatch):
    monkeypatch.setattr(belongings, "gold_count", lambda *_: 500)
    s = _player()
    s.progress = SimpleNamespace(lesson_prices={"0002350E": {"skill": "Block", "cost": 210}})
    refused = session.PlaySession._unaffordable_trainer(s, {"type": "go_to", "ref": "0002350E"})
    assert refused["outcome"] == "refused" and "3000" in refused["hint"]
    monkeypatch.setattr(belongings, "gold_count", lambda *_: 3500)
    assert session.PlaySession._unaffordable_trainer(s, {"type": "go_to", "ref": "0002350E"}) is None


def test_lessons_query_below_the_reserve_sets_no_gold_target_and_offers_practice(monkeypatch):
    from vibqa.play import advancement

    s = _player()
    s.training = advancement.Training({"C": ("Scout", ("Blade", "Heavy Armor"))}, {}, {})
    s.training.use_settings["ftrainingcostmult"] = 10
    s.saved_stats = {"skills": dict.fromkeys(advancement.SKILL_NAMES, 10)}
    s.magic = None
    s.world = SimpleNamespace(providers={"0000000A": {"base": "0000000B", "offers": ["Trainer Block"]}})
    s.name_of = lambda ref, base: "Trainer"
    s.cur.update(pos=[0, 0, 0], nearby=[dict(ft=35, ref="A", base="B", pos=[3, 4, 0], dead=0, hostile=0)])
    s.cur["possessions"] = {"items_complete": True, "items": [{"id": "F", "count": 500}]}
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Block"})
    result = opportunities.lesson_budget(s)
    assert result["lessons"] == [] and result["keep_in_reserve"] == 3000
    assert "funding_gap" not in result and "Do not save up" in result["check"]
    assert result["free_practice"][0]["skill"] == "Block"
    s.cur["possessions"]["items"][0]["count"] = 3500
    assert opportunities.lesson_budget(s)["lessons"][0]["skill"] == "Block"


def test_enchanted_gear_is_marked_unrepairable_below_journeyman_and_the_click_refused():
    """v15ah t131-138: the enchanted Arena Light Raiment was picked again and again as practice."""
    s = _player()
    s.saved_stats = {"skills": {"Armorer": 16}}
    s.training = SimpleNamespace(durability={
        "00000AAA": ("ARMO", "Arena Light Raiment", 100, True),
        "00000BBB": ("ARMO", "Iron Cuirass", 100, False),
    })
    obs = {"possessions": {"items": [{"id": "00000AAA"}, {"id": "00000BBB"}]}}
    menu = {"kind": "item_selection", "text": ["Repair"], "repair_hammers": 1, "options": [
        {"i": 0, "label": "Arena Light Raiment", "stats": {"condition": 95}},
        {"i": 1, "label": "Iron Cuirass", "stats": {"condition": 60}}, {"i": 2, "label": "Exit"}]}
    opportunities.mark_magic_repairs(s, obs, menu)
    raiment, cuirass, _ = menu["options"]
    assert raiment["repairable"] is False and "50" in raiment["why"] and "16" in raiment["why"]
    assert "repairable" not in cuirass
    s._shown_menu = menu
    refused = session.PlaySession._unrepairable_pick(s, {"type": "menu_select", "option": 0})
    assert session.PlaySession._unrepairable_pick(s, {"type": "menu_select", "option": 1}) is None
    assert refused["outcome"] == "refused" and refused["hint"] == raiment["why"]
    s.saved_stats["skills"]["Armorer"] = 50
    fresh = {**menu, "options": [dict(o) for o in menu["options"]]}
    for o in fresh["options"]:
        o.pop("repairable", None)
    opportunities.mark_magic_repairs(s, obs, fresh)
    assert "repairable" not in fresh["options"][0]


def test_field_practice_names_a_held_journal_quest_that_leads_outside_town():
    """v15ai t79-90: the journal sent DeepSeek to Fallen Rock Cave, but no lead named it."""
    s = _player()
    s.quest_catalog[7] = quest_log.Quest("Unfinished Business", (
        (40, "Maglir tells me his contract was to find the scholar's journal within Fallen Rock Cave."),
    ))
    s.saved_journal = quest_log.SavedJournal(((7, 40, 0), (2, 20, 0)), 1)
    lead = opportunities.field_leads(s, {"Block", "Heavy Armor", "Armorer"})
    assert lead["skills"] == ["Block", "Heavy Armor"]
    titles = [job["title"] for job in lead["held_jobs"]]
    assert titles == ["The Arena", "Unfinished Business"]
    assert "Fallen Rock Cave" in lead["held_jobs"][1]["saved_entry"] and "real fights" in lead["check"]
    assert "no healing potion" in lead["before_you_go"]  # v17o went out without one
    s.completed_quests.append("Unfinished Business")
    assert [job["title"] for job in opportunities.field_leads(s, {"Block"})["held_jobs"]] == ["The Arena"]
    assert opportunities.field_leads(s, {"Armorer", "Mercantile"}) == {}


def test_field_practice_suggests_walking_to_a_held_job_in_another_town_only_when_the_town_is_known():
    """v15aj t41: the named jobs were ogres and a gang; the road there is the gentle option."""
    s = _player()
    assert "walk_the_road" not in opportunities.field_leads(s, {"Block"})  # town unknown
    s.world = SimpleNamespace(region=lambda cell: "Chorrol", place=lambda cell: "Fighters Guild")
    lead = opportunities.field_leads(s, {"Block"})
    area = lead["held_jobs"][0]["area"]
    assert area in lead["walk_the_road"] and "not fast travel" in lead["walk_the_road"]
    s.world = SimpleNamespace(region=lambda cell: area, place=lambda cell: "")
    assert "walk_the_road" not in opportunities.field_leads(s, {"Block"})


def test_a_held_job_against_foes_that_already_beat_you_is_deferred_and_listed_last():
    """v17ac/v15aw: Legacy Lost sent both agents to clear the Weatherleah ogres; they died there."""
    s = _player(too_strong={"0x00094076": {"name": "Redguard Valley Ogre Groundling", "you_lost": 45,
                                           "it_lost_pct": 26}})
    s.quest_catalog[9] = quest_log.Quest("Legacy Lost", (
        (10, "Weatherleah, my family's home, is overrun by ogres. Clear them out of the farm."),
    ))
    s.saved_journal = quest_log.SavedJournal(((9, 10, 0), (2, 20, 0)), 1)
    lead = opportunities.field_leads(s, {"Block"})
    legacy = next(job for job in lead["held_jobs"] if job["title"] == "Legacy Lost")
    assert "already beat you" in legacy["deferred"] and lead["held_jobs"][-1] is legacy
    assert "deferred" not in lead["held_jobs"][0]
