from pathlib import Path
from types import SimpleNamespace

from vibqa.play import opportunities, quest_log, session, v3
from vibqa.play.walkthrough import Walkthrough, load_plan


def _reader():
    return SimpleNamespace(
        cur={"cell_id": "000000A0"}, world=SimpleNamespace(region=lambda _: "Skingrad"),
        quest_catalog={1: quest_log.Quest("Paranoia", ((10, "Meet at midnight."),))},
        saved_journal=quest_log.SavedJournal((), 0), completed_quests=[],
    )


def _search(s, **kwargs):
    action = v3.validate_reply_v3(
        dict(action=dict(type="consult", topic="jobs", **kwargs), why="Consider work"), clean=True,
    )["action"]
    reply = session.PlaySession._skill_for(s, action)()
    assert reply["frames"] == reply["steps"] == 0
    return reply


def test_local_search_keeps_the_drivers_reason_for_lower_priority_and_a_field_option(monkeypatch):
    from vibqa.play import progress

    s = _reader()
    s.progress = progress.Progress()
    s.training_focus = ("Intelligence", "Strength", "Willpower")
    s.saved_journal = quest_log.SavedJournal(((1, 10, 0),), 1)
    s.quest_updates = quest_log.Updates()
    s.progress.agenda.goals = [
        dict(goal="Get supplies", horizon="short", reason="No reserves"),
        dict(goal="Improve skills", horizon="long", reason="A harder job is ahead"),
        dict(goal="Paranoia", horizon="short", reason="Come back with a new lead"),
    ]
    option = {"scouting_option": {"place": "Nearby cave"}}
    monkeypatch.setattr(opportunities, "field_option", lambda _: option)
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: set())
    result = _search(s, query="Skingrad")
    row = next(r for r in result["jobs"] if r["title"] == "Paranoia")
    assert row["your_plan"] == {
        "short_rank": 2, "reason": "Come back with a new lead", "first": "Get supplies",
    }
    assert row["journal"] == "Meet at midnight."
    assert result["scouting_option"]["place"] == "Nearby cave"
    exact = _search(s, query="Paranoia")
    assert exact["jobs"][0]["your_plan"] == row["your_plan"]
    assert "scouting_option" not in exact
    s.progress.agenda.goals.reverse()
    assert "scouting_option" not in _search(s, query="Skingrad")
    assert "your_plan" not in _search(s, query="Paranoia")["jobs"][0]


def test_missing_local_reference_suggests_discovery_without_inventing_a_job():
    s = _reader()
    s.world.region = lambda _: "Rivertown"
    result = _search(s, query="Rivertown")
    assert not result["jobs"] and "consult curiosity" in result["local_search"]
    assert "local_search" in _search(s)
    assert "local_search" not in _search(s, query="missing person")
    assert "local_search" not in _search(s, query="Rivertown", page=2)
    assert "local_search" not in _search(_reader())


def test_local_work_uses_unconfirmed_opening_text_when_the_reference_has_no_listings():
    s = _reader()
    s.goal = {"self_directed": True}
    s.world.region = lambda _: "River Town"
    text = "I heard a rumor in River Town about a visitor."
    reward = "In River Town Pat offered me a reward for finding the cart."
    s.quest_catalog = {
        1: quest_log.Quest("Relative", ((10, "Meet in River Township."),)),
        2: quest_log.Quest("Later", ((10, "Go south."), (20, reward))),
        3: quest_log.Quest("Done", ((10, reward),)),
        4: quest_log.Quest("Known", ((10, reward),)),
        5: quest_log.Quest("Pending", ((10, reward),)),
        6: quest_log.Quest("Rumor", ((10, text),)),
        7: quest_log.Quest("Work", ((10, reward),)),
        8: quest_log.Quest("Copy", ((10, reward),)),
        9: quest_log.Quest("Copy", ((10, text),)),
        10: quest_log.Quest("Visitor", ((10, text),)),
        11: quest_log.Quest("Orders", ((10, "I've been assigned to travel to River Town for gold."),)),
        12: quest_log.Quest("Purchase", ((10, "I just bought a house in River Town."),)),
    }
    s.quest_updates = quest_log.Updates()
    s.quest_updates.pending.add("pending")
    s.completed_quests = ["Done"]
    s.saved_journal = quest_log.SavedJournal(((4, 10, 0),), 4)
    result = _search(s, query="River Town")
    assert result["jobs"] == [] and result["outcome"] == "no_match"
    leads = result["possible_leads"]
    assert "reference" in leads["source"] and leads["more"]
    assert [r["title"] for r in leads["rows"]] == ["Work", "Rumor"]
    assert leads["rows"][0]["opening"] == reward
    assert "payment" not in leads["rows"][0]
    assert _search(s)["possible_leads"] == leads
    more = _search(s, query="River Town", page=2)["possible_leads"]
    assert [r["title"] for r in more["rows"]] == ["Visitor"] and not more["more"]
    assert "possible_leads" not in _search(s, query="Pat")
    s.goal = {}
    assert "possible_leads" not in _search(s, query="River Town")
    s.goal = {"self_directed": True}
    s.saved_journal = None
    assert "possible_leads" not in _search(s, query="River Town")


def test_no_listing_is_a_reference_gap_even_outside_the_requested_area(monkeypatch):
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Alteration"})
    s = _reader()
    result = _search(s, query="Rivertown")
    assert result["outcome"] == "no_match" and result["jobs"] == []
    assert "trade" in result["search_check"] and "practice_check" not in result
    assert "search_check" not in _search(s, query="Rivertown", page=2)
    assert "search_check" not in _search(s, query="Skingrad")


def test_paid_work_keeps_payment_conditions_and_journal_separate():
    s = _reader()
    first = _search(s)
    assert first["jobs"][0]["title"] == "Paranoia"
    assert first["jobs"][0]["journal"] == "not_in_saved_log"
    assert first["more"]
    assert not {j["title"] for j in first["jobs"]} & {j["title"] for j in _search(s, page=2)["jobs"]}
    assert "150" in first["jobs"][0]["payment"]
    assert "danger" in first["jobs"][0]["risk"]
    assert _search(s, query="Chorrol")["jobs"][0]["title"] == "Separated at Birth"
    assert "50" in _search(s, query="Reynald")["jobs"][0]["payment"]
    assert _search(s, query="Skingrad Recommendation")["jobs"][0]["title"] == "Skingrad Recommendation"
    assert "after" in _search(s, query="Nirnroot")["jobs"][0]["payment"]
    s.saved_journal = quest_log.SavedJournal(((1, 10, 0),), 1)
    current = _search(s, query="Glarthir")["jobs"][0]
    assert current["journal"] == "Meet at midnight."
    assert "available" not in current and "ref" not in current
    s.completed_quests.append("PARANOIA")
    assert not _search(s, query="Glarthir")["jobs"]
    s.saved_journal = None
    assert _search(s, query="Reynald")["jobs"][0]["journal"] == "unknown"


def test_work_comparison_uses_open_minor_gaps_and_keeps_area_and_specific_queries_scoped(monkeypatch):
    s = _reader()
    s.world.region = lambda _: "Chorrol"
    assert "compare_elsewhere" not in _search(s, query="Chorrol")
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Block", "Armorer", "Sneak"})
    s.completed_quests = ["Separated at Birth", "Legacy Lost", "The Killing Field"]
    result = _search(s, query="Chorrol")
    assert result["jobs"][0]["title"] == "Canvas the Castle"
    assert result["jobs"][0]["possible_minor_practice"] == []
    other = result["compare_elsewhere"]
    assert other["title"] == "The Desolate Mine"
    assert other["possible_minor_practice"] == ["Armorer", "Block", "Sneak"]
    assert "compare_elsewhere" not in _search(s, query="Canvas the Castle")
    s.completed_quests.append("The Desolate Mine")
    assert _search(s, query="Chorrol")["compare_elsewhere"]["title"] == "A Rat Problem"
    assert _search(s, query="Block")["jobs"][0]["title"] == "A Rat Problem"
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Speechcraft"})
    result = _search(s, query="Chorrol")
    assert result["jobs"][0]["possible_minor_practice"] == ["Speechcraft"]
    assert "compare_elsewhere" not in result


def test_income_comparison_keeps_unlisted_areas_local_and_distinguishes_late_pay(monkeypatch):
    s = _reader()
    s.world.region = lambda _: "River Town"
    s.progress = SimpleNamespace(past_prices=lambda: [{"gold_each": 159}])
    s.cur["possessions"] = {"items_complete": True, "items": [{"id": "0000000F", "count": 23}]}
    s.magic = object()
    s.quest_catalog[2] = quest_log.Quest("Canvas the Castle", ((10, "Find a portrait."),))
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Block"})
    page = _search(s, query="River Town")
    assert page["outcome"] == "no_match" and not page["jobs"] and page["local_search"]
    assert page["early_income_option"]["title"] == "Paranoia"
    assert "completion_income_option" not in page
    s.completed_quests.append("Paranoia")
    page = _search(s, query="River Town")
    other = page["completion_income_option"]
    assert other["title"] == "Canvas the Castle" and other["area"] == "Chorrol"
    assert "only at resolution" in other["risk"] and "200" in other["payment"]
    assert other["short_of_previous_healing_quote"] == 136
    assert other["possible_minor_practice"] == [] and "early_income_option" not in page
    assert "compare_elsewhere" not in page
    s.completed_quests.extend(["The Killing Field", "Legacy Lost", "Separated at Birth"])
    listed = _search(s, query="Chorrol")
    assert any(job["title"] == other["title"] for job in listed["jobs"])
    assert "completion_income_option" not in listed
    assert "completion_income_option" not in _search(s, query="River Town", page=2)
    assert "completion_income_option" not in _search(s, query="Other Town")
    assert "completion_income_option" not in _search(s, query="The Arena")
    s.cur["possessions"]["items_complete"] = False
    assert "completion_income_option" not in _search(s, query="River Town")
    s.cur["possessions"]["items_complete"] = True
    s.progress.past_prices = lambda: [{"gold_each": 250}]
    assert "completion_income_option" not in _search(s, query="River Town")
    s.progress.past_prices = lambda: [{"gold_each": 159}]
    s.saved_journal = quest_log.SavedJournal(((2, 10, 0),), 1)
    assert "completion_income_option" not in _search(s, query="River Town")


def test_early_income_can_outweigh_skill_count_when_a_healing_quote_is_unaffordable(monkeypatch):
    s = _reader()
    s.world.region = lambda _: "Chorrol"
    s.progress = SimpleNamespace(past_prices=lambda: [{"gold_each": 159}])
    s.magic = object()
    purse = {"items_complete": True, "items": [{"id": "0000000F", "count": 104}]}
    s.cur["possessions"] = purse
    s.completed_quests.append("Separated at Birth")
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Block", "Armorer", "Sneak"})
    monkeypatch.setattr(opportunities.focus_options, "compare", lambda _: {"options": []})
    result = _search(s, query="Chorrol")
    other = result["early_income_option"]
    assert other["title"] == "Paranoia" and other["possible_minor_practice"] == ["Sneak"]
    assert "150" in other["payment"] and "danger" in other["risk"]
    assert other["short_of_previous_healing_quote"] == 55
    assert opportunities.query(s, "compare")["early_income_option"] == other
    assert "early_income_option" not in _search(s, query="Canvas the Castle")
    assert "early_income_option" not in _search(s, query="Chorrol", page=2)
    purse["items_complete"] = False
    assert "early_income_option" not in _search(s, query="Chorrol")
    purse["items_complete"] = True
    purse["items"][0]["count"] = 159
    assert "early_income_option" not in _search(s, query="Chorrol")
    purse["items"][0]["count"] = 104
    s.saved_journal = quest_log.SavedJournal(((1, 10, 0),), 1)
    assert "early_income_option" not in _search(s, query="Chorrol")
    s.saved_journal = quest_log.SavedJournal((), 0)
    s.quest_updates = SimpleNamespace(pending={"paranoia"})
    assert "early_income_option" not in _search(s, query="Chorrol")
    s.quest_updates = None
    s.completed_quests.append("Paranoia")
    assert "early_income_option" not in _search(s, query="Chorrol")


def test_existing_work_pairs_open_attributes_only_with_saved_participation_and_supplies(monkeypatch):
    s = _reader()
    s.quest_catalog[2] = quest_log.Quest("The Arena", ((20, "I am now a combatant."),))
    s.training_focus = ("Speed", "Endurance", "Agility")
    s.saved_journal = quest_log.SavedJournal(((2, 20, 0),), 1)
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Block", "Light Armor", "Armorer"})
    assert _search(s, query="Arena")["jobs"][0]["journal"] == "I am now a combatant."
    assert not opportunities.ongoing_work(s)
    monkeypatch.setattr(opportunities.belongings, "emergency_potion", lambda *args: {"count": 1})
    lead = opportunities.ongoing_work(s)
    assert lead["title"] == "The Arena" and "Owyn" in lead["start"]
    assert lead["possible_minor_practice"] == {"Speed": ["Light Armor"], "Endurance": ["Armorer", "Block"]}
    assert lead["saved_entry"] == "I am now a combatant." and "risk" in lead
    assert "ref" not in lead and "available" not in lead
    s.quest_catalog[4] = quest_log.Quest("The Killing Field", ((10, "Meet the brothers."),))
    s.saved_journal = quest_log.SavedJournal(((4, 10, 0), (2, 20, 0)), 1)
    lead = opportunities.ongoing_work(s)
    assert lead["title"] == "The Killing Field" and lead["alternative"]["title"] == "The Arena"
    assert "risk" in lead["alternative"] and "payment" in lead["alternative"]
    s.saved_journal = quest_log.SavedJournal(((2, 20, 0),), 1)
    s.completed_quests.append("THE ARENA")
    assert not opportunities.ongoing_work(s)
    s.completed_quests.clear()
    s.quest_updates = SimpleNamespace(pending={"the arena"})
    assert not opportunities.ongoing_work(s)
    s.quest_updates = None
    s.quest_catalog[3] = s.quest_catalog[2]
    assert not opportunities.ongoing_work(s)
    del s.quest_catalog[3]
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Block", "Armorer"})
    assert not opportunities.ongoing_work(s)
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Block", "Light Armor"})
    s.saved_journal = quest_log.SavedJournal((), 1)
    assert not opportunities.ongoing_work(s)


def test_search_exact_title_excludes_later_jobs_that_mention_it():
    s = _reader()
    assert [r["title"] for r in _search(s, query="a rat problem")["jobs"]] == ["A Rat Problem"]
    s.completed_quests = ["A Rat Problem"]
    assert _search(s, query="A Rat Problem")["jobs"] == []
    assert _search(s, query="Lelles")["jobs"][0]["title"] == "The Unfortunate Shopkeeper"


def test_job_route_rechecks_the_saved_assignment_when_a_note_names_the_destination():
    s = _reader()
    s.quest_catalog = {9: quest_log.Quest("The Desolate Mine", ((10, "Deliver supplies."),))}
    s.note = "Desolate Mine contract. Improve Block along the way."
    view = {"mode": "game", "last": {"action": "survey"}, "survey_query": "path to Desolate Mine"}
    check = opportunities.route_check(s, view)
    assert check["quest"] == "The Desolate Mine" and "Burz" in check["how_to_inquire"]
    trip = {"last": {"result": {"topic": "destinations", "route": {"target": "Desolate Mine"}}}}
    assert opportunities.route_check(s, trip) == check
    assert opportunities.route_check(s, {"place": "Desolate Mine"}, arrival=True) == check
    for change in ({"survey_query": "other mine"}, {"last": {"action": "wait"}},
                   {"nearby": [{"hostile": True, "dead": False}]}, {"guide_check": check}):
        assert not opportunities.route_check(s, dict(view, **change))
    for note in ("Explore the county", "Desolate Miners Club"):
        s.note = note
        assert not opportunities.route_check(s, view)
    s.note = "Head for the Desolate Mine to deliver."
    s.saved_journal = quest_log.SavedJournal(((9, 10, 0),), 9)
    assert not opportunities.route_check(s, view)
    s.saved_journal = quest_log.SavedJournal((), 0)
    s.quest_updates = SimpleNamespace(pending={"the desolate mine"})
    assert not opportunities.route_check(s, view)
    s.quest_updates = None
    s.completed_quests = ["THE DESOLATE MINE"]
    assert not opportunities.route_check(s, view)


def test_field_defense_is_searchable_without_asserting_access_or_guaranteeing_income(monkeypatch):
    s = _reader()
    s.world.region = lambda _: "Chorrol"
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Block", "Armorer", "Sneak"})
    card = next(j for j in _search(s, query="Block")["jobs"] if j["title"] == "The Killing Field")
    assert card["title"] == "The Killing Field" and card["journal"] == "unknown"
    assert card["possible_minor_practice"] == ["Armorer", "Block"]
    assert "both die" in card["payment"] and "No guaranteed cash" in card["risk"]
    assert _search(s, query="Rallus Odiil")["jobs"][0]["title"] == card["title"]
    s.completed_quests.append(card["title"])
    assert not _search(s, query="Valus Odiil")["jobs"]


def test_repeated_contact_can_resurface_other_saved_work_without_guessing_from_the_guide(monkeypatch):
    s = _reader()
    s.quest_catalog = {
        1: quest_log.Quest("Separated at Birth", ((20, "Meet his brother."),)),
        2: quest_log.Quest("The Killing Field", ((10, "Agreed to help."),)),
    }
    s.saved_journal = quest_log.SavedJournal(((1, 20, 0),), 1)
    view = dict(mode="game", last_checkpoint=dict(minor_ranks_needed_at_least=3),
                repeated_greeting=dict(name="Guilbert Jemane", attempts=3))
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Block"})
    assert not opportunities.other_work(s, view)
    s.saved_journal = quest_log.SavedJournal(((1, 20, 0), (2, 10, 0)), 1)
    choice = opportunities.other_work(s, view)
    assert choice["title"] == "The Killing Field" and choice["last_saved_entry"] == "Agreed to help."
    assert choice["possible_minor_practice"] == ["Block"] and "risk" in choice
    for change in (dict(pursuit=True), dict(pending_checkpoint=True), dict(repeated_greeting={}),
                   dict(repeated_greeting=dict(name="Valus Odiil", attempts=4))):
        assert not opportunities.other_work(s, dict(view, **change))
    s.quest_updates = quest_log.Updates()
    s.quest_updates.pending.add("the killing field")
    assert not opportunities.other_work(s, view)
    s.quest_updates.saved()
    s.completed_quests = ["The Killing Field"]
    assert not opportunities.other_work(s, view)
    s.completed_quests.clear()
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Speechcraft"})
    assert not opportunities.other_work(s, view)


def test_cash_shortfall_uses_an_observed_price_only_when_planning_without_reserves():
    s = _reader()
    s.progress = SimpleNamespace(past_prices=lambda: [{"gold_each": 159}])
    view = dict(mode="game", last_checkpoint=dict(minor_ranks_needed_at_least=1),
                healing_shortage=dict(gold=7))
    assert opportunities.funding(s, view)["short_of_previous_healing_quote"] == 152
    assert not opportunities.funding(s, dict(view, injury={"missing_hp": 42}))
    assert not opportunities.funding(s, dict(view, healing_shortage=dict(gold=159)))
    assert not opportunities.funding(s, dict(view, healing_shortage={}))
    s.progress.past_prices = lambda: []
    assert not opportunities.funding(s, view)


def test_subject_search_and_inquiry_work_before_acceptance_or_focus_and_outside_town(monkeypatch):
    s = _reader()
    first = _search(s, query="Agility")["jobs"]
    assert any("Sneak" in job["matching_skills"] for job in first)
    assert not any("possible_minor_practice" in job for job in first)
    assert "Marksman" in _search(s, query="marksman")["jobs"][0]["matching_skills"]
    assert not _search(s, query="Luck")["jobs"]
    assert not opportunities.assignment_start("A Rat", [])
    assert not opportunities.assignment_start("A Rat Problem", ["A RAT PROBLEM"])
    assert "Azzan" in opportunities.assignment_start("A Rat Problem", [])["how_to_inquire"]
    s.world.region = lambda _: ""
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Sneak"})
    assert _search(s, query="Chorrol")["compare_elsewhere"]["area"] != "Chorrol"


def test_specific_assignment_search_does_not_send_reader_to_unrelated_job_in_same_city():
    follow_up = opportunities.job_passage("Legacy Lost Weatherleah", None)
    assert "ogres" in follow_up["instruction"] and "Sabine Laul" in follow_up["instruction"]
    assert follow_up["instruction"].startswith("Legacy Lost.")
    assert "Weatherleah" not in opportunities.job_passage("Separated at Birth", None)["instruction"]
    guide = Walkthrough(load_plan(Path(session.__file__).parent / "walkthroughs/field_training.txt"))
    reply = guide.read("Skingrad Recommendation Erthor", place="Skingrad")
    assert reply["instruction"].startswith("Skingrad Recommendation.")
    assert "Bleak Flats Cave" in reply["instruction"]
    assert guide.read("Skingrad paid work")["instruction"].startswith("Paid work.")


def test_contract_query_keeps_new_contact_directions_ahead_of_a_later_job():
    guide = Walkthrough(load_plan(Path(session.__file__).parent / "walkthroughs/field_training.txt"))
    directions = ("Excellent. You are now an Associate in the Fighters Guild. You should report to either "
                  "Azzan in Anvil or Burz gro-Khash in Cheydinhal for contracts.")
    query = "Fighters Guild contract"
    broad = guide.read(query, place="Fighters Guild", reply=directions)
    assert "Azzan" in broad["instruction"] and "Anvil" in broad["instruction"]
    assert "Maglir" not in broad["instruction"]
    # Unrelated replies and explicit titles or pages must stay independent of the new context.
    assert guide.read(query, reply="Azzan in Anvil") == guide.read(query)
    assert guide.read("Unfinished Business", reply=directions) == guide.read("Unfinished Business")
    assert guide.read(page=1, reply=directions) == guide.read(page=1)
    assert guide.from_dialogue({"quest": "Opportunities", "topic": "Training", "completed": True}) is None


def test_guide_can_retrieve_the_same_job_by_speaker_or_title_without_diluting_local_pages():
    s = _reader()
    s.guide = Walkthrough(load_plan(Path(session.__file__).parent / "walkthroughs/field_training.txt"))
    s._entered_world = False
    s.progress = SimpleNamespace(recent_briefing=lambda **_: None)

    def read(**kwargs):
        return session.PlaySession._skill_for(s, dict(type="consult", topic="guide", **kwargs))()

    for query in ("Glarthir", "Paranoia", "Skingrad Paranoia", "Paranoia midnight"):
        result = read(query=query)
        assert result["outcome"] == "read" and result["walkthrough_entry"]["quest"] == "Paranoia"  # AI-585
        assert "midnight" in result["walkthrough_entry"]["start"]
        entry = opportunities.job_passage(query, None)
        assert entry["instruction"].startswith("Paranoia.") and "midnight" in entry["instruction"]
        assert s.guide.guidance(5, entry)["source"]["file"] == "jobs.json"
        assert s.guide.recent_request(5, "A", entry) is None
        assert s.guide.recent_request(6, "A", None)["instruction"] == entry["instruction"]
    assert read(page=1)["passage"]["instruction"].startswith("Opportunities.")
    assert read(query="Unfinished Business")["walkthrough_entry"]["quest"] == "Unfinished Business"
    assert read(query="Zzzzzz")["outcome"] == "no_match"
    assert "gold" in read(query="gold")["passage"]["instruction"]


def test_scheduled_job_details_available_on_demand_outside_summary():
    s = _reader()
    summary = _search(s, query="Thoronir")["jobs"][0]
    assert "details" not in summary
    for query in ("Agarmir", "Thoronir", "Unfriendly Competition follow Thoronir"):
        entry = opportunities.job_passage(query, None)
        assert "11 pm" in entry["instruction"] and "garden" in entry["instruction"]
        assert "Agarmir" in entry["instruction"] and "midnight" in entry["instruction"]
    assert "evidence" in opportunities.job_passage("Paranoia", None)["instruction"]
    assert opportunities.job_passage("midnight", None) is None  # ambiguous reference


def test_wait_preview_keeps_times_for_the_job_named_in_the_note():
    menu = {"kind": "sleep_wait", "options": [{"label": "Wait"}, {"label": "Cancel"}],
            "text": ["11 hours", "Heartfire 2, 3E433", "Sundas 10:49 pm"]}
    note = "Unfriendly Competition: find Thoronir after the wait."
    view = opportunities.wait_preview(menu, note, [])
    assert view["if_confirmed"] == "09:49" and view["next_day"]
    assert "11 pm" in view["guide_schedule"] and "midnight" in view["guide_schedule"]
    assert "mausoleum" not in view["guide_schedule"].casefold()
    for other, done in (("Work", []), (note, ["Unfriendly Competition"]), (note + " Paranoia", [])):
        assert "guide_schedule" not in opportunities.wait_preview(menu, other, done)
    menu["text"] = ["1 hour", "Sundas 12:59 am"]
    assert opportunities.wait_preview(menu, "", []) == {"if_confirmed": "01:59", "next_day": False}
    menu["text"] = ["24 hours", "Sundas 12:59 pm"]
    assert opportunities.wait_preview(menu, "", []) == {"if_confirmed": "12:59", "next_day": True}
    assert not opportunities.wait_preview({**menu, "options": [{"label": "Cancel"}]}, note, [])
    for text in ([], ["11 hours", "10:65 pm"], ["0 hours", "10:55 pm"], menu["text"] + ["3 hours"]):
        assert not opportunities.wait_preview({**menu, "text": text}, note, [])


def test_repeated_empty_local_search_names_the_towns_that_list_work():
    s = _reader()
    s.world.region = lambda _: "Nowhereville"
    first = _search(s, query="Nowhereville")
    assert first["outcome"] == "no_match" and "repeat_check" not in first
    again = _search(s, query="Nowhereville")
    assert "2 times" in again["repeat_check"] and "Anvil" in again["repeat_check"]
    assert "Nowhereville" not in again["repeat_check"].split("elsewhere:")[1]
    assert "repeat_check" not in _search(s, query="Anvil")


def test_dialogue_marks_unheard_topics_that_lead_to_work():
    s = _reader()
    s.quest_catalog[2] = quest_log.Quest("Unfinished Business", ((10, "Ask Modryn."),))
    menu = {"kind": "dialogue", "text": ["Lum gro-Baroth"], "options": [
        {"i": 0, "label": "Weatherleah"}, {"i": 1, "label": "Contracts"}, {"i": 2, "label": "Chorrol"},
        {"i": 3, "label": "Unfinished Business"}, {"i": 4, "label": "Rumors"},
        {"i": 7, "label": "Nirnroot", "already_heard": True}, {"i": 8, "label": "Fighters Guild"},
        {"i": 5, "label": "Glarthir", "already_heard": True, "heard_from_this_npc": True},
        {"i": 6, "label": "Goodbye"},
    ]}
    opportunities.annotate_work_topics(s, menu)
    rows = {o["label"]: o.get("work_topic") for o in menu["options"]}
    assert rows["Weatherleah"] == "Legacy Lost" and rows["Contracts"] == "guild or paid work"
    assert rows["Unfinished Business"] == "Unfinished Business"
    assert rows["Chorrol"] is None and rows["Rumors"] is None and rows["Goodbye"] is None
    assert rows["Glarthir"] is None and rows["Nirnroot"] is None and rows["Fighters Guild"] is None
    s.completed_quests = ["Legacy Lost"]
    menu["options"][0].pop("work_topic")
    opportunities.annotate_work_topics(s, menu)
    assert "work_topic" not in menu["options"][0]


def test_a_job_finished_on_an_earlier_branch_is_not_offered_again():
    # AI-291: completed_quests was empty after a restart, so a paid, finished job kept being
    # listed and the driver went back to its giver over and over.
    s = _reader()
    s.quest_updates = quest_log.Updates()
    s.quest_catalog = {
        1: quest_log.Quest("Paranoia", ((10, "Meet at midnight."), (100, "He paid me.")), frozenset({1})),
    }
    s.saved_journal = quest_log.SavedJournal(((1, 10, 0),), 1)
    assert not quest_log.finished(s.quest_catalog, s.saved_journal, "Paranoia")
    assert any(r["title"] == "Paranoia" for r in _search(s, query="Skingrad")["jobs"])
    s.saved_journal = quest_log.SavedJournal(((1, 100, 1), (1, 10, 0)), 1)
    assert quest_log.finished(s.quest_catalog, s.saved_journal, "Paranoia")
    result = _search(s, query="Skingrad")
    assert not any(r["title"] == "Paranoia" for r in result["jobs"])
    assert result["already_finished"] == ["Paranoia"] and "do not ask again" in result["finished_note"]
    journal = quest_log.query(s.quest_catalog, s.saved_journal, "Paranoia")
    assert journal["quests"][0]["finished"] is True
