"""AI-260: a lesson's skill also rises with use, for no gold, often on a job outside town."""

from types import SimpleNamespace

from vibqa.play import belongings, opportunities, quest_log, session


def _player(entries=()):
    return SimpleNamespace(
        cur={"cell_id": "000000A0"},
        quest_catalog={2: quest_log.Quest("The Arena", ((20, "I am now a combatant."),))},
        saved_journal=quest_log.SavedJournal(tuple(entries), 1), completed_quests=[],
    )


def test_block_practice_is_free_and_names_a_held_combat_job_and_travel_outside():
    lead = opportunities.free_practice(_player([(2, 20, 0)]), "Block")
    assert lead["costs_gold"] == 0 and "block" in lead["how"].casefold()
    assert [job["title"] for job in lead["your_jobs"]] == ["The Arena"]
    assert "jobs_to_take" not in lead and "outside town" in lead["outdoors"]
    assert "healing" in lead["check"]


def test_an_untaken_job_is_offered_with_how_to_start_it_and_a_finished_one_is_not():
    s = _player()
    lead = opportunities.free_practice(s, "Heavy Armor")
    assert lead["jobs_to_take"][0]["title"] == "The Arena" and lead["jobs_to_take"][0]["start"]
    s.completed_quests.append("The Arena")
    lead = opportunities.free_practice(s, "Heavy Armor")
    assert "jobs_to_take" not in lead and "your_jobs" not in lead and lead["how"]


def test_town_skills_get_the_free_use_without_sending_the_player_outdoors():
    lead = opportunities.free_practice(_player(), "Mercantile")
    assert lead["how"] and "outdoors" not in lead and "carry healing" not in lead["check"]
    assert opportunities.free_practice(_player(), "Not A Skill") == {}


def test_an_open_trainer_menu_shows_the_price_beside_the_free_alternative():
    menu = {"kind": "training", "text": ["Block", "Cost: 210", "Your Gold: 250", "Training"]}
    lead = opportunities.lesson_alternative(_player([(2, 20, 0)]), menu)
    assert lead["lesson_cost"] == 210 and lead["gold_after_lesson"] == 40
    assert lead["skill"] == "Block" and lead["your_jobs"]
    assert opportunities.lesson_alternative(_player(), {"kind": "dialogue", "text": ["Block"]}) == {}


def test_a_lessons_query_with_no_reachable_lesson_still_answers_with_free_practice(monkeypatch):
    monkeypatch.setattr(opportunities, "lesson_budget", lambda _: {})
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Block", "Armorer"})
    reply = opportunities.query(_player([(2, 20, 0)]), "lessons")
    assert reply["outcome"] == "read" and "no gold" in reply["check"]
    assert [lead["skill"] for lead in reply["free_practice"]] == ["Armorer", "Block"]
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: set())
    assert opportunities.query(_player(), "lessons")["outcome"] == "no_match"


def test_a_refused_walk_to_an_unaffordable_trainer_carries_the_free_practice(monkeypatch):
    monkeypatch.setattr(belongings, "gold_count", lambda *_: 107)
    s = _player([(2, 20, 0)])
    s.cur["possessions"] = {}
    s.progress = SimpleNamespace(lesson_prices={"0002350E": {"skill": "Block", "cost": 210}})
    refused = session.PlaySession._unaffordable_trainer(s, {"type": "go_to", "ref": "0002350E"})
    assert refused["outcome"] == "refused"
    assert refused["free_practice"]["your_jobs"][0]["title"] == "The Arena"
    quotes = session.PlaySession._lesson_quotes(s, [{"ref": "0002350E", "name": "Lum"}])
    assert "block" in quotes[0]["practice_free"].casefold()
