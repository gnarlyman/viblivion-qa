from types import SimpleNamespace

import pytest

from vibqa.play import advancement, opportunities, session, v3, vision
from vibqa.play.progress import Progress, opened_book


def _session():
    person = dict(ft=35, ref="A", base="B", pos=[3, 4, 0], dead=0, hostile=0)
    return SimpleNamespace(
        training=advancement.Training(
            {"C": ("Scout", ("Blade", "Heavy Armor"))}, {"00000010": "Heavy Armor"}, {}
        ),
        saved_stats={
            "level": 1, "attributes": {"Endurance": 50}, "class_id": "C",
            "attribute_skill_counts": [{"Endurance": 3}],
            "skills": dict.fromkeys(advancement.SKILL_NAMES, 10),
            "ready_to_level_up": False, "skill_advance_count": 8,
        },
        name_of=lambda ref, base: "Trainer" if ref else "Boots",
        world=SimpleNamespace(providers={"0000000A": {"base": "0000000B", "offers": ["Trainer Block"]}}),
        training_focus=(),
        magic=None,
        lesson_gold_reserve=0,  # these tests cover affordability; AI-261 reserve separately
        cur={
            "pos": [0, 0, 0], "nearby": [person],
            "possessions": {"items": [dict(ft=20, id="10", equipped=True, count=1)]},
        },
    )


def test_unfunded_lesson_shows_relevant_practice_and_risk_without_promising_a_rank(monkeypatch):
    s = _session()
    s.progress = Progress()
    s.training_focus = ("Endurance", "Willpower", "Speed")
    s.saved_stats["attributes"].update(Willpower=30, Speed=40)
    s.saved_stats["attribute_skill_counts"][0].update(Willpower=4, Speed=9)
    s.cur["possessions"].update(items_complete=True, items=[dict(id="F", count=8)])
    s.training.use_settings["ftrainingcostmult"] = 10
    record = dict(intervals=2, with_progress=1, ranks_gained=0)
    monkeypatch.setattr(s.progress.practice, "history", lambda t, skill: {
        "Block": {"guarding in combat": record, "paid lessons": record},
        "Armorer": {"reading skill books": record},
    }.get(skill, {}))
    monkeypatch.setattr(s.progress.practice, "recent_fight", lambda: {
        "level": 1, "lowest_observed_hp_pct": 30, "major_gains_between_saves": 2,
    })
    result = opportunities.query(s, "lessons")
    assert result["funding_gap"]["skill"] == "Block"
    option, = result["prior_practice"]["methods"]
    assert option == dict(attribute="Endurance", skill="Block", activity="guarding in combat", **record)
    assert result["prior_practice"]["last_fight_interval"]["lowest_observed_hp_pct"] == 30
    record["with_progress"] = 0
    assert "prior_practice" not in opportunities.query(s, "lessons")
    record["with_progress"] = 1
    s.saved_stats["attribute_skill_counts"][0]["Endurance"] = 8
    assert "prior_practice" not in opportunities.query(s, "lessons")


def test_consult_links_the_actual_build_to_local_options_without_acting():
    s = _session()
    raw = dict(action=dict(type="consult", topic="opportunities", query="endurance"), why="Plan")
    action = v3.validate_reply_v3(raw, clean=True)["action"]
    reply = session.PlaySession._skill_for(s, action)()
    assert reply["frames"] == reply["steps"] == 0
    end = reply["opportunities"]["Endurance"]
    assert end["gains_to_4"] == 5
    assert end["minor"]["Block"]["possible_trainer"] == dict(
        name="Trainer", ref="0000000A", dead=False, hostile=False, distance_xy=5,
    )
    assert end["major"]["Heavy Armor"]["equipped_or_known"] == ["Boots"]
    assert not s.training_focus
    assert "opportunities" not in opportunities.query(s)
    assert set(opportunities._USES) == set(advancement.SKILL_NAMES)
    with pytest.raises(v3.P.ActionError):
        v3.validate_reply_v3(raw)


@pytest.mark.parametrize("term, group, skill", [
    ("  bLoCk ", "minor", "Block"), ("heavy armor", "major", "Heavy Armor"),
])
def test_skill_query_shows_only_requested_skill_with_governing_attribute(term, group, skill):
    s = _session()
    s.training_focus = ("Speed", "Strength", "Intelligence")
    full = opportunities.query(s, "Endurance")["opportunities"]["Endurance"]
    action = dict(type="consult", topic="opportunities", query=term)
    reply = session.PlaySession._skill_for(s, action)()
    assert reply["frames"] == reply["steps"] == 0
    assert reply["opportunities"] == {"Endurance": {
        "gains_to_4": 5, "plus_4": full["plus_4"], group: {skill: full[group][skill]},
    }}
    assert "opportunities" not in opportunities.query(s, "armor")
    assert s.training_focus == ("Speed", "Strength", "Intelligence")


def test_opportunity_comparison_is_read_only_and_carries_saved_risk(monkeypatch):
    from vibqa.play import focus_options

    s = _session()
    s.progress = Progress()
    assert opportunities.query(s, "compare")["outcome"] == "unavailable"
    monkeypatch.setattr(focus_options, "compare", lambda session: {"options": [dict(focus=["A", "B", "C"])]})
    monkeypatch.setattr(s.progress.practice, "recent_fight", lambda: {"lowest_observed_hp_pct": 7})
    action = dict(type="consult", topic="opportunities", query="compare")
    reply = session.PlaySession._skill_for(s, action)()
    assert reply["options"] and reply["frames"] == reply["steps"] == 0
    assert reply["previous_fight_interval"]["lowest_observed_hp_pct"] == 7
    assert not s.training_focus
    s.saved_stats["attributes"].update(Speed=30, Intelligence=30)
    options = opportunities.query(s, "Speed, ENDURANCE, Intelligence")
    assert list(options["opportunities"]) == ["Speed", "Endurance", "Intelligence"]
    assert "opportunities" not in opportunities.query(s, "Speed,Speed,Intelligence")
    assert not s.training_focus


def test_minor_lesson_budget_filters_unavailable_work_and_preserves_healing_reserve(monkeypatch):
    s = _session()
    s.cur.update(cell_id="00000012")
    s.training.use_settings["ftrainingcostmult"] = 10
    s.progress = Progress()
    s.cur["possessions"].update(items_complete=True, items=[{"id": "F", "count": 150}])
    s.training_focus = ("Agility", "Speed", "Endurance")
    s.saved_stats["skills"].update(Sneak=6, Armorer=18)
    monkeypatch.setattr(opportunities, "_work_needs", lambda _: {"Block", "Armorer", "Sneak"})

    def locations(query, cell, pos, loaded, count):
        assert "0000000A" in loaded
        if query != "trainer sneak":
            return []
        return [dict(name="Coach", static=True, region="Town", cell_name="The Inn",
                     estimated_walk=3400, _provider_ref="0000000D")]

    s.world.service_locations = locations
    action = dict(type="consult", topic="opportunities", query="lessons")
    result = session.PlaySession._skill_for(s, action)()
    local, mapped = result["lessons"]
    assert local["skill"] == "Block" and local["gold_after_estimate"] == 50
    assert local["possible_trainer"]["dead"] is False
    assert mapped["skill"] == "Sneak" and mapped["gold_after_estimate"] == 90
    assert mapped["mapped_place"] == "The Inn" and "0000000D" not in str(mapped)
    assert result["frames"] == result["steps"] == 0
    s.progress.service_menus["0000000D"] = frozenset({"Barter"})
    assert opportunities.query(s, "lessons")["lessons"] == [local]
    s.cur["nearby"][0]["dead"] = 1
    assert not opportunities.query(s, "lessons").get("lessons")
    s.cur["nearby"][0]["dead"] = 0
    s.magic = object()
    monkeypatch.setattr(s.progress, "past_prices", lambda: [{"gold_each": 100}])
    result = opportunities.query(s, "lessons")
    assert result["outcome"] == "read" and result["lessons"] == []
    assert result["reserved_for_prior_healing_quote"] == 100
    assert result["lesson_without_reserve"] == local
    assert "both" in result["check"]
    assert result["funding_gap"] == {
        "skill": "Block", "lesson_gold_estimate": 100, "additional_gold_needed": 50,
    }
    # Restore the cheaper mapped lesson, then empty the purse. Quote only with a confirmed balance.
    s.progress.service_menus.clear()
    s.cur["possessions"]["items"] = []
    result = opportunities.query(s, "lessons")
    assert result["gold"] == 0 and result["funding_gap"]["additional_gold_needed"] == 160
    assert result["funding_gap"]["skill"] == "Sneak"
    assert "lesson_without_reserve" not in result
    s.cur["possessions"]["items"] = [{"id": "F", "count": 65}]
    result = opportunities.query(s, "lessons")
    assert not result["lessons"] and result["funding_gap"]["additional_gold_needed"] == 95
    lead = result["lesson_without_reserve"]
    assert lead["skill"] == "Sneak" and lead["gold_after_estimate"] == 5
    assert lead["mapped_place"] == "The Inn" and "0000000D" not in str(lead)
    s.cur["possessions"]["items"] = [{"id": "F", "count": 150}]
    s.cur["possessions"]["items"][0]["count"] = 200
    assert opportunities.query(s, "lessons")["lessons"][0]["skill"] == "Block"
    assert "lesson_without_reserve" not in opportunities.query(s, "lessons")
    s.cur["possessions"]["items_complete"] = False
    unknown_gold = opportunities.query(s, "lessons")  # no priced lessons, but practice is still free (AI-260)
    assert "lessons" not in unknown_gold and unknown_gold["free_practice"]


def test_checked_potion_shelves_preserve_uncertainty_and_offer_a_previous_quote():
    s = _session()
    s.progress = Progress()
    s.cur.update(cell_id="00000012", rot=[0, 0, 0])
    s.world.providers["0000000A"]["offers"] = ["Potion merchant"]
    s.world.place = lambda cell: "Market"
    s.world.service_locations = lambda *args: [
        dict(type="SPAWN", static=True, cell="00000012", name="Shopkeeper", _provider_ref="0000000B",
             ref=None, pos=[5, 0, 0], possible_services=["Potion merchant"])
    ]
    view = dict(mode="game", last_checkpoint=dict(ranks_to_plus_4={"Speed": 2}),
                healing_shortage={"gold": 100})

    def check(ref, sale=False, side="container", title="Alchemy"):
        dialog = dict(kind="dialogue", text=["Trader"], options=[dict(label="Barter"), dict(label="Goodbye")])
        person = dict(name="Trader", ref=ref, dead=False, type="NPC_")
        s.progress.remember_visit(dict(
            action=dict(type="activate"), model_obs=dict(cell="A", target=person),
            model_obs_after=dict(menu=dialog),
        ))
        effect = dict(effect="Restore Health", range="self", magnitude=8, hostile=False, detrimental=False)
        remedy = dict(category="Potions", label="Remedy", effects=[effect], stats=dict(value=93))
        items = [remedy] if sale else []
        page = dict(kind="container", showing=side, text=["Trader", title], barter={"your_gold": 100},
                    options=items + [dict(label="All items tab"), dict(label="Exit")])
        s.progress.remember_visit(dict(action=dict(type="menu_select"), model_obs=dict(menu=dialog),
                                       model_obs_after=dict(menu=page, cell="A", place="Guild Hall")))

    def survey():
        return vision.compact(vision.survey(s, "potion merchant"))

    check("0000000A", side="inventory")
    check("0000000A", title="Weapons")
    assert "healing_seen" not in survey()[0]
    check("0000000B", sale=True)
    check("0000000A")
    first, second = survey()
    assert first["healing_seen"] is True and "ref" not in first and first["static"]
    assert second["healing_seen"] is False and second["dead"] is False
    hint = opportunities.funding(s, view)["previous_offer"]
    assert hint["gold_each"] == 93 and hint["survey"] == "path to Guild Hall"
    tab = dict(kind="container", showing="container", text=["Alchemy", "Trader"], barter={"your_gold": 100},
               options=[dict(label="All items tab"), dict(label="Show your inventory"), dict(label="Exit")])
    assert opportunities.empty_shelf(s.progress, tab)["previous_offer"] == hint
    assert not opportunities.empty_shelf(s.progress, dict(tab, showing="inventory"))
    assert not opportunities.empty_shelf(s.progress, dict(tab, barter={}))
    assert not opportunities.empty_shelf(s.progress, dict(tab, options=tab["options"] + [dict(label="Wine")]))
    assert not opportunities.empty_shelf(s.progress, dict(tab, text=["Trader"]))
    cheap = dict(tab, barter={"your_gold": 10})
    assert "previous_offer" not in opportunities.empty_shelf(s.progress, cheap)
    talk = dict(kind="dialogue", text=["Trader"], options=[dict(label="Barter"), dict(label="Goodbye")])
    assert s.progress.checked_shelf("A", talk)["healing_seen"] is False
    assert not s.progress.checked_shelf("B", talk)
    assert not s.progress.checked_shelf("A", dict(talk, text=["Different speaker"]))
    assert not s.progress.checked_shelf("A", dict(talk, options=[]))
    assert "previous_offer" not in opportunities.funding(s, {**view, "healing_shortage": {"gold": 90}})
    check("0000000A", sale=True)
    assert survey()[0]["healing_seen"] is True
    assert not s.progress.checked_shelf("A", talk)


def test_observed_services_supersede_static_training_leads_until_a_new_visit():
    s = _session()
    s.progress = Progress()
    s.cur.update(cell_id="00000012", rot=[0, 0, 0])
    s.world.place = lambda cell: "Guild"
    view = dict(mode="game", last_checkpoint=dict(
        ranks_to_plus_4={"Endurance": 4}, minor_ranks_needed_at_least=3,
    ))

    def visit(*labels, speaker="Trainer"):
        person = dict(ref="0000000A", type="NPC_", name="Trainer", dead=False)
        menu = dict(kind="dialogue", text=[speaker], options=[dict(label=label) for label in labels])
        s.progress.remember_visit(dict(
            action=dict(type="activate"), model_obs=dict(cell="00000012", target=person),
            model_obs_after=dict(menu=menu),
        ))

    visit("Rumors", "Barter")
    visit("Barter", "Goodbye", speaker="Another NPC")
    assert opportunities.local_lead(s, s.cur, view)["skill"] == "Block"
    visit("Barter", "Goodbye")
    assert opportunities.local_lead(s, s.cur, view) is None
    assert "possible_trainer" not in opportunities.query(s, "Endurance")[
        "opportunities"]["Endurance"]["minor"]["Block"]
    [hit] = vision.compact(vision.survey(s, "trainer Block"))
    assert hit["last_dialogue"] == {"service": "Training", "shown": False}
    assert hit["dead"] is False
    visit("Training", "Goodbye")
    assert opportunities.local_lead(s, s.cur, view)["skill"] == "Block"
    assert vision.survey(s, "trainer Block")[0]["last_dialogue"] == {"service": "Training", "shown": True}


def test_lesson_budget_uses_saved_rank_and_only_reports_verified_gold():
    s = _session()
    view = dict(mode="game", last_checkpoint=dict(
        ranks_to_plus_4={"Endurance": 4}, minor_ranks_needed_at_least=3,
    ))
    assert "lesson_gold_estimate" not in opportunities.local_lead(s, s.cur, view)
    s.training.use_settings["ftrainingcostmult"] = 10.0
    s.cur["possessions"]["items"].append(dict(id="F", count=85, ft=27))
    s.saved_stats["skills"]["Armorer"] = 11
    assert opportunities.local_lead(s, s.cur, view)["lesson_gold_estimate"] == 100
    assert "gold" not in opportunities.query(s, "Endurance")
    s.cur["possessions"]["items_complete"] = True
    assert opportunities.local_lead(s, s.cur, view) is None
    result = opportunities.query(s, "Endurance")
    assert result["gold"] == 85
    assert result["opportunities"]["Endurance"]["minor"]["Block"]["possible_trainer"]
    s.cur["possessions"]["items"][-1]["count"] = 100
    assert opportunities.local_lead(s, s.cur, view)["gold"] == 100
    assert result["opportunities"]["Endurance"]["minor"]["Armorer"]["lesson_gold_estimate"] == 110
    assert "price" in result["check"]


def test_spells_are_suggested_at_the_saved_skill_tier_only_without_a_known_example():
    s = _session()
    s.training.schools = {"DTCT": "Mysticism", "ZSKA": "Conjuration"}
    s.saved_stats["attributes"]["Intelligence"] = 35
    s.saved_stats["skills"]["Conjuration"] = 25
    options = opportunities.query(s, "Intelligence")["opportunities"]["Intelligence"]["minor"]
    assert options["Mysticism"]["survey"] == "spell merchant novice Mysticism"
    assert options["Conjuration"]["survey"] == "spell merchant Conjuration"
    assert "survey" not in options["Alchemy"]
    s.cur["possessions"]["spells"] = [dict(id="10")]
    s.magic = SimpleNamespace(describe=lambda _: dict(
        name="Find Life", kind="spell", effects=[dict(code="DTCT")],
    ))
    updated = opportunities.query(s, "Intelligence")["opportunities"]["Intelligence"]["minor"]
    assert updated["Mysticism"]["equipped_or_known"] == ["Find Life"]
    assert "survey" not in updated["Mysticism"]


def test_milestone_only_when_the_chosen_plan_still_needs_minor_skills():
    view = dict(mode="game", last_checkpoint=dict(
        minor_ranks_needed_at_least=13, minor_skills_for_focus={"Endurance": ["Block"]},
    ))
    assert "one verified minor rank" in opportunities.milestone(view)
    for changed in (
        {"mode": "menu"}, {"nearby": [{"hostile": True, "dead": False}]}, {"pursuit": True},
        {"injury": {"missing_hp": 20}}, {"stalled": "route"}, {"last_checkpoint": {}},
        {"last": {"result": {"outcome": "hazard_near"}}},
        {"last_checkpoint": {"minor_ranks_needed_at_least": 3}},
        {"last_checkpoint": {**view["last_checkpoint"], "minor_ranks_needed_at_least": 0}},
    ):
        assert opportunities.milestone({**view, **changed}) is None


def test_mapped_books_offer_routes_without_granting_permission_or_a_live_reference(monkeypatch):
    s = _session()
    s.cur.update(cell_id="0000000A", nearby=[])
    s.training.books = {"0000000C": "Armorer"}
    s.progress = Progress()
    view = dict(mode="game", nearby=[], last_checkpoint=dict(
        ranks_to_plus_4={"Endurance": 4}, minor_ranks_needed_at_least=3,
    ))
    mapped = dict(
        static=True, name="Trade Secrets", ref="0000000D", cell="0000000E", cell_name="Library",
        type="BOOK", skill="Armorer", book_base="0000000C", pos=[1, 2, 3], estimated_walk=300,
    )

    def lookup(skills, cell, pos, loaded, opened, limit):
        if "Armorer" in skills and "0000000C" not in opened and "0000000D" not in loaded:
            return [mapped]
        return []

    s.world.skill_book_locations = lookup
    s.world.same_space = lambda *args: False
    lead = opportunities.local_lead(s, s.cur, view)
    assert lead["mapped_book"]["survey"] == "skill book Armorer"
    assert not session.PlaySession._nearby_refs(dict(view, local_training=lead))
    assert lead["mapped_book"] == opportunities.query(s, "Endurance")["mapped_books"]["Armorer"]
    row, = vision.compact(vision.survey(s, "skill book Armorer"))
    assert row["static"] and "ref" not in row and row["cell_name"] == "Library"
    assert not vision.survey(s, "skill book Block")
    mapped["estimated_walk"] = 9000
    assert not opportunities.local_lead(s, s.cur, view)
    s.cur.update(nearby=[dict(ft=21, ref="D", base="C", pos=[25, 0, 0])])
    monkeypatch.setattr(vision.skills, "interaction_approach", lambda *a: None)
    live, = vision.compact(vision.survey(s, "skill books"))
    assert live["ref"] == "0000000D" and not live["static"] and live["skill"] == "Armorer"
    s.cur.update(target=dict(ref="D"), crime_warning=True)
    owned, = vision.survey(s, "skill book")
    assert owned["ref"] == "0000000D"
    s.cur.update(nearby=[], target=None)
    s.progress.opened_books.add("0000000C")
    assert not vision.survey(s, "skill book")


def test_plan_can_finish_with_a_relevant_major_book_but_preserves_the_last_major():
    s = _session()
    s.cur.update(cell_id="0000000A", nearby=[])
    s.saved_stats["attribute_skill_counts"] = [dict(Endurance=7, Intelligence=8, Speed=10)]
    s.saved_stats["attributes"].update(Intelligence=40, Speed=40)
    s.training_focus = ("Endurance", "Intelligence", "Speed")
    s.training.books = {"0000000C": "Heavy Armor"}
    s.progress = Progress()
    mapped = dict(static=True, skill="Heavy Armor", ref="0000000D", cell="0000000E", estimated_walk=100,
                  cell_name="Hall", name="Guide", book_base="0000000C", type="BOOK")
    s.world.skill_book_locations = lambda skills, *_: [dict(mapped)] if "Heavy Armor" in skills else []

    def current():
        plan = advancement.training_progress(s.saved_stats, None, s.training_focus, s.training)
        return dict(mode="game", last_checkpoint=plan)

    view = current()
    assert view["last_checkpoint"]["minor_ranks_needed_at_least"] == 0
    lead = opportunities.local_lead(s, s.cur, view)
    assert lead["major_for"] == "Endurance" and lead["mapped_book"]["major_gains_left_after_rank"] == 1
    assert opportunities.query(s, "Endurance")["mapped_books"]["Heavy Armor"] == lead["mapped_book"]
    assert not opportunities.milestone(view)
    s.saved_stats["skill_advance_count"] = 9
    assert opportunities.local_lead(s, s.cur, current())["mapped_book"]["major_gains_left_after_rank"] == 0
    s.saved_stats["attribute_skill_counts"][0]["Intelligence"] = 7
    assert "mapped_books" not in opportunities.query(s, "Endurance")
    assert opportunities.local_lead(s, s.cur, current()) is None
    s.saved_stats["attribute_skill_counts"][0]["Endurance"] = 8
    assert "mapped_books" not in opportunities.query(s, "Endurance")


def test_live_study_lead_tracks_opened_titles_and_never_grants_a_rank():
    s = _session()
    s.progress = Progress()
    s.training.books = {"0000000C": "Armorer"}
    view = dict(mode="game", nearby=[], last_checkpoint=dict(
        ranks_to_plus_4={"Endurance": 4}, minor_ranks_needed_at_least=3,
    ))
    s.cur["nearby"] = [dict(ft=21, ref="D", base="C", pos=[25, 0, 0])]
    lead = opportunities.local_lead(s, s.cur, view)
    assert lead["skill"] == "Armorer" and lead["book"]["ref"] == "0000000D"
    assert lead["book"] == opportunities.query(s, "Endurance")["opportunities"]["Endurance"]["minor"][
        "Armorer"
    ]["book"]
    assert session.PlaySession._nearby_refs(dict(view, local_training=lead)) == {"0000000D"}
    s.cur.update(target=dict(ref="D", base="C", form_type=21), crime_warning=True)
    assert "without taking" in opportunities.local_lead(s, s.cur, view)["book"]["check"]
    s.progress.access_warnings["0000000D"] = "BOOK"
    assert opportunities.local_lead(s, s.cur, view)["book"]["ref"] == "0000000D"
    s.cur.update(crime_warning=False)
    record = dict(
        before=s.cur, model_obs=dict(target=dict(ref="0000000D", type="BOOK")),
        action=dict(type="activate"), model_obs_after=dict(menu=dict(kind="inventory")),
    )
    s.progress.remember_visit(record)
    assert opportunities.local_lead(s, s.cur, view)
    s.progress.remember_visit(dict(record, model_obs_after=dict(menu=dict(kind="book"))))
    s.cur["nearby"][0]["ref"] = "E"
    assert not opportunities.local_lead(s, s.cur, view)
    assert s.saved_stats["skills"]["Armorer"] == 10


def test_access_warning_follows_book_search_across_cells_until_rechecked():
    s = _session()
    s.cur.update(cell_id="0000000A", nearby=[])
    s.training.books = {"0000000C": "Armorer"}
    s.progress = Progress()
    view = dict(mode="game", last_checkpoint=dict(
        ranks_to_plus_4={"Endurance": 4}, minor_ranks_needed_at_least=3,
    ))
    mapped = dict(
        static=True, name="Book", ref="0000000D", cell="0000000E", cell_name="Library",
        region="Port", type="BOOK", skill="Armorer", book_base="0000000C", estimated_walk=300,
        getting_there={"ref": "0000000F", "name": "Hall"},
    )
    s.world.skill_book_locations = lambda *a: [mapped]
    s.world.door_destination = lambda ref: "0000000E" if ref == "0000000F" else ""

    def query():
        return opportunities.query(s, "Endurance")

    mapped["mapped_owner"] = "no confirmed match"
    assert query()["mapped_books"]["Armorer"]["region"] == "Port"
    s.cur.update(target=dict(form_type=24, ref="F"), crime_warning=True)
    assert not opportunities.local_lead(s, s.cur, view)
    seen = {"target": dict(type="DOOR", ref="0000000F", crime_warning=True)}
    s.progress.remember_visit({"model_obs_after": seen})
    s.cur["target"] = None
    mapped["getting_there"] = {"ref": "0000000A", "name": "Another entrance"}
    assert "mapped_books" not in query()
    hit, = vision.skill_books(s, s.cur, {"Armorer"})
    assert "entrance" in hit["prior_crime_warning"]
    assert "prior_crime_warning" not in mapped
    s.cur.update(target=dict(form_type=24, ref="F"), crime_warning=False)
    assert opportunities.local_lead(s, s.cur, view)["mapped_book"]["name"] == "Book"
    seen["target"]["crime_warning"] = False
    s.progress.remember_visit({"model_obs_after": seen})
    s.cur["target"] = None
    assert query()["mapped_books"]


def test_activated_book_can_still_be_fading_in_when_the_gate_freezes():
    progress = Progress()
    record = dict(
        before=dict(target=dict(ref="D", base="C", form_type=21)),
        model_obs=dict(target=dict(ref="0000000D", type="BOOK")), action=dict(type="activate"),
        after=dict(mode=1, fade_lock=1, stop_reason="menu_opened", delivered={"key_down": 0}),
    )
    progress.remember_visit(record)
    assert not progress.opened_books
    record["after"]["delivered"]["key_down"] = 1
    assert opened_book(record) == "0000000C"
    assert opened_book(dict(record, action={"type": "consult"})) is None
    assert opened_book(dict(record, before={"target": {"ref": "E", "base": "C", "form_type": 21}})) is None
    progress.remember_visit(record)
    assert progress.opened_books == {"0000000C"}


def test_live_stealth_option_depends_on_stance_focus_and_occupant(monkeypatch):
    s = _session()
    s.progress = Progress()
    s.cur["nearby"].clear()
    s.saved_stats["attributes"]["Agility"] = 42
    s.saved_stats["attribute_skill_counts"][0]["Agility"] = 3
    monkeypatch.setattr(advancement.Training, "rank_progress", lambda *args: None)
    creature = dict(type="CREA", ref="FF000934", dead=False, hostile=False, dist=1067)
    body = dict(sneaking=False, swimming=False)
    view = dict(mode="game", interior=True, cell="00015C2D", body=body, nearby=[creature],
                last_checkpoint=dict(ranks_to_plus_4={"Agility": 5}, minor_ranks_needed_at_least=5))

    def lead(**changes):
        return opportunities.local_lead(s, s.cur, {**view, **changes})

    for override in (dict(static=True), dict(dead=True), dict(dead=None), dict(hostile=True),
                     dict(hostile=None), dict(dist=100), dict(type="NPC_")):
        assert not lead(nearby=[dict(creature, **override)])
    assert not lead(nearby=[creature, dict(type="NPC_", dead=False, dist=80)])
    assert not lead(interior=False) and not lead(injury=True) and not lead(target=creature)
    assert not lead(body={}) and not lead(body=dict(body, sneaking=True))
    assert not lead(last_checkpoint=dict(ranks_to_plus_4={"Speed": 4}))
    stats = dict(s.saved_stats, level=1, ready_to_level_up=False,
                 skills=dict.fromkeys(advancement.SKILL_NAMES, 10))
    for turn in range(2):
        option = lead()
        assert option["skill"] == "Sneak" and option["minor_for"] == "Agility"
        assert option["scout_near"]["dead"] is False and option["scout_near"]["hostile"] is False
        s.progress.development.observe(dict(model_turn=turn, action=dict(type="survey"),
                                            model_obs=dict(view, local_training=option)), stats)
    assert not lead() and lead(cell="00015C2E")


def test_observing_a_named_person_can_make_sneak_useful_in_public(monkeypatch):
    s = _session()
    s.progress = Progress()
    s.note = "Delivery. Observe Rila publicly, report back after dusk."
    s.saved_stats["attributes"]["Agility"] = 42
    s.saved_stats["attribute_skill_counts"][0]["Agility"] = 3
    monkeypatch.setattr(advancement.Training, "rank_progress", lambda *args: None)
    npc = dict(type="NPC_", ref="00000342", name="Rila Val", dead=False, hostile=False, dist=310)
    body = dict(sneaking=False, swimming=False)
    view = dict(mode="game", interior=False, cell="00015C2D", body=body, nearby=[npc],
                target=dict(type="DOOR", crime_warning=True),
                last_checkpoint=dict(ranks_to_plus_4={"Agility": 5}, minor_ranks_needed_at_least=5))

    def lead(**changes):
        return opportunities.local_lead(s, s.cur, {**view, **changes})

    option = lead()
    assert option["skill"] == "Sneak" and option["scout_near"] == {
        "ref": "00000342", "name": "Rila Val", "dead": False, "hostile": False, "dist": 310,
    }
    assert "follow" in option["use"] and "sneak" in option["use"]
    assert not lead(body=dict(body, sneaking=True)) and not lead(injury=True)
    assert not lead(last_checkpoint={"ranks_to_plus_4": {"Speed": 1}})
    assert not lead(nearby=[npc, dict(npc, ref="00000343", name="Rila Van")])
    for change in (dict(dead=True), dict(hostile=None), dict(static=True), dict(dist=90), dict(name="Ril")):
        assert not lead(nearby=[dict(npc, **change)])
    for s.note in ("Escort Rila to the farm", "Speak to Rila", "Observe the farm", "Watch Rilax"):
        assert not lead()


def test_saved_partial_minor_progress_when_no_local_offer(monkeypatch):
    s = _session()
    s.saved_stats["attributes"]["Agility"] = 42
    s.saved_stats["attribute_skill_counts"][0]["Agility"] = 3
    progress = dict(ranks_to_plus_4={"Endurance": 4, "Agility": 5}, minor_ranks_needed_at_least=7)
    view = dict(mode="game", last_checkpoint=progress)
    estimates = {"Sneak": 72, "Security": 49, "Heavy Armor": 96, "Acrobatics": 90}
    monkeypatch.setattr(advancement.Training, "rank_progress", lambda self, saved, key: estimates.get(key))
    assert opportunities.local_lead(s, s.cur, view)["skill"] == "Block"
    s.cur["nearby"].clear()
    lead = opportunities.local_lead(s, s.cur, view)
    assert lead["skill"] == "Sneak" and lead["minor_for"] == "Agility"
    assert lead["rank_progress_pct_estimate"] == 72 and "use" in lead
    assert not opportunities.local_lead(s, s.cur, dict(view, pursuit=True))
    estimates["Armorer"] = 83
    assert opportunities.local_lead(s, s.cur, view)["skill"] == "Armorer"
    s.cur["possessions"]["items_complete"] = True
    s.cur.update(cell_id="000000AA", nearby=[dict(ft=23, ref="20", base="30", pos=[35, 0, 0])])
    possible = dict(potential=[dict(name="Hammer", source="leveled")])
    s.supply_lists = SimpleNamespace(query=lambda *args: possible)
    assert opportunities.local_lead(s, s.cur, view)["possible_supplies"] == "survey supplies repair"
    s.cur["possessions"]["items"].append(dict(id="0000000C", count=1))
    assert "possible_supplies" not in opportunities.local_lead(s, s.cur, view)
    s.cur["nearby"].clear()
    progress["ranks_to_plus_4"]["Endurance"] = 0
    assert opportunities.local_lead(s, s.cur, view)["skill"] == "Sneak"
    s.saved_stats["skills"]["Sneak"] = 100
    assert opportunities.local_lead(s, s.cur, view) is None


def test_unavailable_recipe_and_repeated_percentage_do_not_crowd_out_leads(monkeypatch):
    s = _session()
    s.progress = Progress()
    s.cur["nearby"].clear()
    s.saved_stats["attributes"]["Intelligence"] = 42
    s.saved_stats["attribute_skill_counts"][0]["Intelligence"] = 3
    plan = dict(ranks_to_plus_4={"Intelligence": 5, "Endurance": 4}, minor_ranks_needed_at_least=7)
    view = dict(mode="game", last_checkpoint=plan)
    estimates = {"Alchemy": 81, "Armorer": 70}
    monkeypatch.setattr(advancement.Training, "rank_progress", lambda self, saved, key: estimates.get(key))
    monkeypatch.setattr(opportunities.belongings, "field_recipe", lambda *args: None)
    for turn in range(2):
        lead = opportunities.local_lead(s, s.cur, view)
        assert lead["skill"] == "Armorer"
        s.progress.development.observe(
            dict(model_turn=turn, action={"type": "survey"}, result={}, model_obs={"local_training": lead}),
            s.saved_stats,
        )
    assert not opportunities.local_lead(s, s.cur, view)
    estimates["Armorer"] += 1
    assert opportunities.local_lead(s, s.cur, view)["skill"] == "Armorer"
    monkeypatch.setattr(opportunities.belongings, "field_recipe", lambda *args: {"recipe": "possible"})
    assert opportunities.local_lead(s, s.cur, view)["skill"] == "Alchemy"


def test_armorer_reconsiders_new_wear_and_access_to_a_hammer(monkeypatch):
    s = _session()
    s.progress = Progress()
    s.cur["nearby"].clear()
    plan = dict(ranks_to_plus_4={"Endurance": 1}, minor_ranks_needed_at_least=1)
    view = dict(mode="game", last_checkpoint=plan)
    monkeypatch.setattr(advancement.Training, "rank_progress",
                        lambda self, saved, key: 85 if key == "Armorer" else None)
    wear = {}
    monkeypatch.setattr(opportunities.belongings, "repair_options", lambda *args: wear.copy())

    def lead():
        return opportunities.local_lead(s, s.cur, view)

    def see_twice(turn):
        for t in range(turn, turn + 2):
            row = lead()
            assert row and row["rank_progress_pct_estimate"] == 85
            s.progress.development.observe(
                dict(model_turn=t, action={"type": "survey"}, result={}, model_obs={"local_training": row}),
                s.saved_stats,
            )
        assert not lead()

    see_twice(0)
    wear.update(repair_hammers=0, worn_at_save=[dict(name="Boots", enchanted=False, condition_pct=93)])
    assert not lead()
    wear["previous_offer"] = dict(gold_each=19, gold_after_one=2)
    assert lead()["maintenance"]["previous_offer"]["gold_each"] == 19
    see_twice(2)
    wear.pop("previous_offer")
    wear["repair_hammers"] = 1
    wear["worn_at_save"][0]["enchanted"] = True
    assert not lead()
    wear["worn_at_save"][0]["enchanted"] = False
    assert lead()["maintenance"]["repair_hammers"] == 1
    assert not opportunities.local_lead(s, s.cur, dict(view, mode="menu"))
    see_twice(4)


def test_local_lead_only_for_relevant_minor_with_a_gap_and_a_quiet_moment():
    s = _session()
    progress = {"ranks_to_plus_4": {"Endurance": 5}, "minor_ranks_needed_at_least": 3}
    view = dict(mode="game", last_checkpoint=progress)
    lead = opportunities.local_lead(s, s.cur, view)
    assert lead["skill"] == "Block" and lead["possible_trainer"]["dead"] is False
    assert lead["minor_for"] == "Endurance" and lead["rank"] == 10
    assert lead["ranks_to_plus_4"] == 5 and "gold" not in lead
    s.cur["possessions"]["items"].append(dict(ft=27, id="F", count=183))
    assert "gold" not in opportunities.local_lead(s, s.cur, view)
    s.cur["possessions"]["items_complete"] = True
    assert opportunities.local_lead(s, s.cur, view)["gold"] == 183
    s.cur["possessions"]["items"].pop()
    assert opportunities.local_lead(s, s.cur, view)["gold"] == 0
    for change in (dict(mode="menu"), dict(pursuit=True), dict(injury={"missing_hp": 18}),
                   dict(nearby=[dict(hostile=True, dead=False)]), dict(last_checkpoint={})):
        assert not opportunities.local_lead(s, s.cur, {**view, **change})
    assert not opportunities.local_lead(s, {**s.cur, "nearby": []}, view)
    s.cur["nearby"][0].update(dead=1)
    assert not opportunities.local_lead(s, s.cur, view)
    s.cur["nearby"][0].update(dead=0)
    progress["ranks_to_plus_4"]["Endurance"] = 0
    assert not opportunities.local_lead(s, s.cur, view)
    progress["ranks_to_plus_4"]["Endurance"] = 5
    s.saved_stats["skills"]["Block"] = 100
    assert not opportunities.local_lead(s, s.cur, view)


@pytest.mark.parametrize("change", [dict(dead=1), dict(dead=None), dict(hostile=1), dict(base="C")])
def test_live_trainers_require_identity_and_known_safe_status(change):
    s = _session()
    s.cur["nearby"][0].update(change)
    s.training_focus = ("Endurance",)
    s.saved_stats["skills"]["Armorer"] = 100
    row = opportunities.query(s)["opportunities"]["Endurance"]
    assert "Armorer" not in row["minor"]
    assert "possible_trainer" not in row["minor"]["Block"]
    s.saved_stats.pop("class_id")
    assert opportunities.query(s)["outcome"] == "unavailable"


def test_a_held_back_lesson_hides_its_paid_lesson_history_and_shows_free_practice(monkeypatch):
    """AI-261 v15ag t195: past lesson ranks beside past guarding made the held-back lesson look better."""
    s = _session()
    s.lesson_gold_reserve = 3000
    s.progress = Progress()
    s.training.use_settings["ftrainingcostmult"] = 10
    s.cur["possessions"].update(items_complete=True, items=[dict(id="F", count=500)])
    record = dict(intervals=3, with_progress=3, ranks_gained=3)
    monkeypatch.setattr(s.progress.practice, "history", lambda t, skill: {
        "paid lessons": record, "guarding in combat": record,
    } if skill == "Block" else {"paid lessons": record} if skill == "Armorer" else {})
    minor = opportunities.query(s, "Endurance")["opportunities"]["Endurance"]["minor"]
    assert list(minor["Block"]["prior_save_intervals"]) == ["guarding in combat"]
    assert "3000" in minor["Block"]["lessons_held_back"] and minor["Block"]["practice_free"]
    assert "prior_save_intervals" not in minor["Armorer"]
    s.cur["possessions"]["items"][0]["count"] = 5000
    minor = opportunities.query(s, "Endurance")["opportunities"]["Endurance"]["minor"]
    assert "paid lessons" in minor["Block"]["prior_save_intervals"]
    assert "lessons_held_back" not in minor["Block"]
