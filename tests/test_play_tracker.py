"""AI-364: goals come from game data, and the first one shown is the one being worked on."""

from types import SimpleNamespace

import pytest

from vibqa.play import market, readiness, tracker


def _need(have, target, met=False, **extra):
    return dict(have=have, target=target, met=met, share=0.0, **extra)


def test_what_practice_hardly_raises_any_more_is_no_goal_for_now(monkeypatch):
    # rt_shara_11 went on casting for a card that said "Use practice" (AI-579).
    s = _session(monkeypatch, willpower=5)
    cards = {r["id"]: r for r in tracker.build(s, {})}
    assert cards["restoration"]["state"] == "open" and "Use practice" in cards["restoration"]["how"]
    s._stash = {"slow_practice": ["Restoration"]}
    card = next(r for r in tracker.build(s, {}) if r["id"] == "restoration")
    assert card["state"] == "later" and "trainer" in card["why"]


def _session(monkeypatch, *, endurance=4, willpower=10, restoration=15, alchemy=12, hammers=0, used=3):
    needs = {"health": _need(130, 176), "skills": _need({}, {}), "condition": _need(60, 85),
             "gear": _need(1, 7, missing={"head": "empty"}),
             "potions": _need({"count": 0, "health": 0}, {"count": 20, "health": 600}),
             "hammers": _need(hammers, 10), "weight": _need(73, 100), "heal_spell": _need(8, 25),
             "shield_spell": _need(False, True)}
    report = {"ready": False, "score": 30, "needs": needs}
    monkeypatch.setattr(readiness, "report", lambda session, obs: report)
    monkeypatch.setattr(market, "pile", lambda session: None)
    names = ("Strength", "Intelligence", "Willpower", "Agility", "Speed", "Endurance", "Personality", "Luck")
    row = {**dict.fromkeys(names, 0), "Endurance": endurance, "Willpower": willpower, "Speed": 10}
    return SimpleNamespace(id="nat_x", cur={}, saved_stats={
        "skills": {"Restoration": restoration, "Alchemy": alchemy, "Blade": 32, "Heavy Armor": 41},
        "attributes": dict.fromkeys(names, 50), "skill_advance_count": used, "ready_to_level_up": used >= 10,
        "attribute_skill_counts": [row]})


def _state(s):
    return {r["id"]: r["state"] for r in tracker.build(s, {})}


def test_goals_follow_the_game_and_say_what_has_to_wait(monkeypatch):
    s = _session(monkeypatch)
    rows = {r["id"]: r for r in tracker.build(s, {})}
    assert rows["endurance"]["have"] == 4 and rows["endurance"]["target"] == 10  # gains, not the attribute
    state = _state(s)
    assert state["endurance"] == state["strength"] == state["hammers"] == state["alchemy"] == "open"
    assert state["restoration"] == "later" and "next level" in rows["restoration"]["why"]
    mine = _session(monkeypatch, willpower=4)
    mine._restless = "0x00000A01"  # practice was blocked here by an enemy out of sight
    for cell, want in (("0x00000A02", "open"), ("0x00000A01", "later")):
        there = {r["id"]: r["state"] for r in tracker.build(mine, {"cell_id": cell})}
        assert there["restoration"] == there["willpower"] == want and there["endurance"] == "open"
    assert state["potions"] == state["heal_spell"] == "later" and state["willpower"] == "done"
    assert state["blade"] == state["heavy_armor"] == "open"  # major gains left to spend on the targets
    assert "finish_level" not in state


def test_one_major_gain_before_the_end_the_missing_gains_come_first(monkeypatch):
    s = _session(monkeypatch, endurance=8, used=9)
    rows = {r["id"]: r for r in tracker.build(s, {})}
    assert rows["blade"]["state"] == "later" and "minor gains come first" in rows["blade"]["why"]


def test_with_the_level_almost_over_intelligence_comes_from_brewing(monkeypatch):
    def how(used):
        s = _session(monkeypatch, endurance=10, used=used)
        s.saved_stats["attribute_skill_counts"][0].update(Intelligence=6)
        s.saved_stats["skills"]["Blade"], s.saved_stats["caster"] = 60, True
        return next(r["how"] for r in tracker.build(s, {}) if r["goal"].startswith("Intelligence"))

    assert "Mysticism" in how(3)
    assert how(9).startswith("Brew") and "Mysticism" not in how(9)  # that spell would end the level


def test_a_full_level_is_finished_and_slept_on_before_anything_else(monkeypatch):
    s = _session(monkeypatch, endurance=10)
    s.saved_stats["attribute_skill_counts"][0]["Strength"] = 10
    assert [r["id"] for r in tracker.build(s, {})][0] == "finish_level"
    s.saved_stats.update(ready_to_level_up=True, skill_advance_count=10)
    first = tracker.build(s, {})[0]
    assert first["id"] == "level_up" and "Endurance +5" in first["how"] and "bedroll" in first["how"]


@pytest.mark.parametrize("action,named,counted", [
    ("loot", "restoration", "hammers"),  # what the user saw: healing practice named, looting done
    ("loot", "armor", "armor"), ("brew", "endurance", "alchemy"), ("practice", "hammers", "willpower"),
    ("travel", "hammers", "hammers"), ("travel", None, "none"), ("attack", "endurance", "endurance"),
])
def test_the_goal_shown_is_the_one_the_action_serves(monkeypatch, action, named, counted):
    s = _session(monkeypatch)
    assert tracker.serve(s, {"type": action}, named) == counted


def test_the_goal_being_worked_on_comes_first(monkeypatch):
    s = _session(monkeypatch)
    tracker.serve(s, {"type": "loot"}, "hammers")
    tracker.serve(s, {"type": "look"}, None)  # a look round goes on with it
    view = tracker.view(s, {})
    assert view["working_on"]["id"] == "hammers" and view["working_on"]["progress"] == "0/10"
    assert "hammers" not in [r["id"] for r in view["open"]]
    assert tracker.status(s, 7)["goals"][0]["horizon"] == "now"


def test_recording_and_presenting_the_same_observation_spend_one_decision(monkeypatch):
    s = _session(monkeypatch)
    # nat_01_k_t03821 -> nat_01_m_t01648: 11 decisions, including 9 for hammers.
    s._stash = {"goals": {"count": 324, "spent": {"hammers": {"n": 9, "value": 0}}, "rest": {}}}
    for goal in ["hammers"] * 8 + ["alchemy", "armor", "hammers"]:
        tracker.view(s, {})  # next driver prompt
        tracker.serve(s, {"type": "travel"}, goal)
        view = tracker.view(s, {})  # model_obs_after
    book = tracker.memory(s)
    assert book["count"] == 335
    assert book["spent"]["hammers"]["n"] == 18
    assert "hammers" not in view["later"]


def test_going_back_and_forth_between_two_goals_does_not_hide_that_neither_moves(monkeypatch):
    # nat_01_i: one shop and one cellar in turn, for 60 decisions.
    s = _session(monkeypatch)
    for n in range(2 * tracker.STALLED + 9):
        tracker.serve(s, {"type": "travel"}, "hammers" if n // 5 % 2 else "alchemy")
        view = tracker.view(s, {})
    assert "without progress" in view["later"]["hammers"] and "without progress" in view["later"]["alchemy"]
    assert "endurance" in [r["id"] for r in view["open"]]
    s.saved_stats["attribute_skill_counts"][0]["Endurance"] = 5  # nothing was spent on it, so no news
    assert "hammers" in tracker.view(s, {})["later"]
    s.saved_stats["skills"]["Alchemy"] = 14  # a step forward opens the others again
    assert "hammers" in [r["id"] for r in tracker.view(s, {})["open"]]


def test_a_level_that_is_earned_asks_for_a_bed(monkeypatch):
    assert _state(_session(monkeypatch, used=10))["level_up"] == "open"


def test_pending_spar_updates_the_tracker_without_changing_the_save(monkeypatch):
    s = _session(monkeypatch, endurance=9)
    s._unsaved_gains = ["Block"]
    assert _state(s)["endurance"] == "done"
    assert s.saved_stats["attribute_skill_counts"][0]["Endurance"] == 9
    s._unsaved_gains = []
    assert _state(s)["endurance"] == "open"


def test_the_last_step_names_the_storage_that_is_used(monkeypatch):
    monkeypatch.setattr("vibqa.play.preparation.only_weight", lambda rep: True)
    herbs = {"Flax Seeds": ("0002F2F2", 90)}
    monkeypatch.setattr("vibqa.play.market.to_pack", lambda session: herbs)
    s = _session(monkeypatch)

    def how(boxes):
        rows = tracker.view(s, {}, {"containers": boxes})
        return next(r["how"] for r in rows["open"] if r["id"] == "weight")

    assert "a sack or barrel in a hall of your guild" in how({})
    box = dict(state="trusted", permitted=True, place="Crumbling Mine", items={"0003365D": {}})
    assert "Go to your storage 000000CA (Crumbling Mine), aim at it" in how({"000000CA": box})
    assert "a sack or barrel" in how({"000000CA": dict(box, state="lost")})
    # shara_after_018 was sent back to the sack three times after everything was in it.
    herbs.clear()
    monkeypatch.setattr("vibqa.play.market.advice", lambda session: "To sell: 2 Chainmail Cuirass.")
    assert how({"000000CA": box}) == "The last thing before Kvatch. To sell: 2 Chainmail Cuirass."


def test_in_her_own_life_the_tools_stay_in_the_pack(monkeypatch):
    from types import SimpleNamespace

    from vibqa.play import preparation

    monkeypatch.setattr(preparation, "only_weight", lambda rep: True)
    monkeypatch.setattr(preparation, "diseases", lambda session, obs: [])
    for goal, packs, room in (("prepare_kvatch", True, 100), ("own_life", False, 50)):
        s = SimpleNamespace(opt=SimpleNamespace(goal=goal))
        assert preparation.packs(s, {}, {}) is packs and readiness.spare_weight(s) == room


def _gear():
    from vibqa.play import apparel

    return apparel.Catalog(
        {"00000A01": apparel.Piece("Rough Leather Shield", 1 << 13, 5, 5.0, False, False),
         "00000A02": apparel.Piece("Fur Shield", 1 << 13, 5, 4.0, False, False),
         "00000A03": apparel.Piece("Rough Leather Boots", 1 << 5, 2, 2.0, False, False)},
        {"00000B01": apparel.Weapon("Steel Shortsword", "Blade", False, 10, 1.0, 100, 12, False),
         "00000B02": apparel.Weapon("Silver Shortsword", "Blade", False, 12, 1.0, 100, 12, False)})


def _hammers(monkeypatch, broken, *, gold=242, held=0, carried=(), lairs=0):
    s = _session(monkeypatch, hammers=held)
    s.apparel, s.broken_items = _gear(), set(broken)
    readiness.report(s, {})["needs"]["condition"]["have"] = 95  # the rest is sound
    names = {f: x.name for f, x in (*s.apparel.by_id.items(), *s.apparel.weapons.items())}
    s.name_of = lambda ref, base: names.get(base)
    monkeypatch.setattr(tracker, "lair", lambda session: {
        "place": "Broken Promises Cave", "distance": 20000, "foes": {"Bandit": 9}, "survey": "path"})
    tracker.memory(s)["lairs"] = {str(n): 0.0 for n in range(lairs)}
    items = [dict(id="0000000F", ft=27, count=gold)]
    items += [dict(id=f, ft=20, count=1) for f in (*broken, *carried)]
    rows = tracker.build(s, {"possessions": {"items_complete": True, "items": items}})
    return "Sabine" in next(r["how"] for r in rows if r["id"] == "hammers")


@pytest.mark.parametrize("broken,extra,buy", [
    (["00000A01"], {}, True),  # the only shield
    (["00000A01"], dict(carried=["00000A02"]), False),  # replaced already (nat_01_r)
    (["00000A03"], {}, False),  # light boots
    (["00000B01"], {}, True), (["00000B01"], dict(carried=["00000B02"]), False),
    (["00000A01"], dict(gold=30), False), (["00000A01"], dict(held=2), False)])
def test_hammers_are_bought_for_gear_that_is_really_missed(monkeypatch, broken, extra, buy):
    assert _hammers(monkeypatch, broken, **extra) is buy


@pytest.mark.parametrize("missing, life, opens", [
    ((), False, True),  # nothing but the hammer and the room for finds
    (("condition",), False, False),  # there are fights to come, which use them up
    ((), True, False)])  # five are enough for a life after Kvatch
def test_the_last_hammers_are_bought_when_nothing_else_is_missing(monkeypatch, missing, life, opens):
    # batch1_knight_020: nine of ten, 1,137 gold, a shop in the same town, and she went on picking flowers.
    s = _session(monkeypatch, hammers=9)
    needs = readiness.report(s, {})["needs"]
    for name, need in needs.items():
        need["met"] = name not in ("hammers", "weight", *missing)
    monkeypatch.setattr(readiness, "own_life", lambda session: life)
    row = next(r for r in tracker.build(s, {}) if r["id"] == "hammers")
    assert (row["state"] == "open") is opens
    if opens:
        gold = {"items_complete": True, "items": [dict(id="0000000F", ft=27, count=1137)]}
        row = next(r for r in tracker.build(s, {"possessions": gold}) if r["id"] == "hammers")
        assert row["how"].startswith("The last thing to buy before Kvatch. Buy 1 hammers")


def test_free_gear_in_a_town_comes_before_a_fight_for_it(monkeypatch):
    from vibqa.play import free_gear

    s = _session(monkeypatch)
    assert tracker.build(s, {})[0]["id"] != "armor"
    row = {"place": "2nd Floor", "city": "Leyawiin", "guild": True, "things": ["Steel Cuirass"]}
    monkeypatch.setattr(free_gear, "offers", lambda session, limit=3: [row])
    first = tracker.build(s, {})[0]
    assert first["id"] == "armor" and "Free to take in Leyawiin" in first["how"]
    monkeypatch.setattr(free_gear, "offers", lambda session, limit=3: [{**row, "city": None}])
    assert tracker.build(s, {})[0]["id"] != "armor"  # a ruin is a fight as well
    only = {**row, "things": ["2 Repair Hammer"]}
    monkeypatch.setattr(free_gear, "offers", lambda session, limit=3: [only])
    rows = {r["id"]: r for r in tracker.build(s, {})}
    assert next(iter(rows)) == "hammers" and "Leyawiin" not in rows["armor"]["how"]


def test_a_stored_practice_weapon_is_named_when_it_beats_the_one_carried():
    from vibqa.play import apparel

    def arm(name, skill, damage):
        return apparel.Weapon(name, skill, False, damage, 1.0, 150, 20, False)

    gear = apparel.Catalog({}, {"000000B1": arm("Iron Mace", "Blunt", 10),
                                "000000B2": arm("Longsword", "Blade", 13),
                                "000000B3": arm("Rusty Iron Dagger", "Blade", 3)})
    box = {"00024B4B": {"state": "trusted", "place": "Tower", "items": {"000000B1": {}, "000000B3": {}}}}
    s = SimpleNamespace(apparel=gear, _stash={"containers": box})
    sword = [{"id": "000000B2"}]
    assert "no Blunt weapon" in (got := tracker._practice_arm(s, sword, {"weapon": "Blunt"})) and (
        "Iron Mace is in your storage 00024B4B (Tower)" in got)
    assert "Rusty Iron Dagger" in tracker._practice_arm(s, sword, {"weapon": "Blade"})
    both = [*sword, {"id": "000000B3"}]
    assert "drawn by itself" in tracker._practice_arm(s, both, {"weapon": "Blade"})
    s.saved_stats = {"skills": {"Blade": 100, "Blunt": 32}, "attributes": {"Strength": 100}}
    assert not any(tracker._practice_arm(s, sword, {"weapon": skill}) for skill in ("Blade", "Blunt"))


def test_carry_weight_waits_when_all_of_the_load_is_in_use(monkeypatch):
    s = _session(monkeypatch)
    monkeypatch.setattr(market, "spare", lambda session: [(3.0, "Club")])
    rows = {r["id"]: r for r in tracker.build(s, {})}
    assert rows["weight"]["state"] == "later" and "Strength" in rows["weight"]["why"]
    monkeypatch.setattr(market, "spare", lambda session: [(35.0, "Iron Cuirass"), (3.0, "Club")])
    rows = {r["id"]: r for r in tracker.build(s, {})}
    assert rows["weight"]["state"] == "open" and "Iron Cuirass (35)" in rows["weight"]["how"]


def test_one_trip_fetches_the_club_and_the_dagger(monkeypatch):
    from vibqa.play import apparel

    def arm(name, skill, damage):
        return apparel.Weapon(name, skill, False, damage, 1.0, 150, 20, False)

    s = _session(monkeypatch, endurance=10, used=7)
    s.saved_stats["attribute_skill_counts"][0]["Strength"] = 7
    s.apparel = apparel.Catalog({}, {
        "000000B1": arm("Club", "Blunt", 4), "000000B2": arm("Dagger", "Blade", 3),
        "000000B3": arm("Iron Mace", "Blunt", 10), "000000B4": arm("Longsword", "Blade", 13)})
    s._stash = {"containers": {"00024B4B": {"state": "trusted", "place": "Tower", "items": {
        "000000B1": {}, "000000B2": {}}}}}
    s.name_of = lambda ref, base: None
    pack = {"possessions": {"items": [{"id": "000000B3"}, {"id": "000000B4"}]}}
    first = tracker.build(s, pack)[0]
    assert first["id"] == "practice_weapon"
    assert "Club is in" in first["how"] and "Dagger is in" in first["how"]


@pytest.mark.parametrize("used,gains,skill", [(7, 7, "Blunt"), (7, 8, "Blade"), (9, 9, "Blunt")])
def test_strength_training_matches_the_next_weapon(monkeypatch, used, gains, skill):
    # nat_01_y m36. Seven gains, three majors left, one reserved. Both cards must say Blunt first.
    from vibqa.play import leveling, preparation

    s = _session(monkeypatch, endurance=10, used=used)
    s.saved_stats["attribute_skill_counts"][0]["Strength"] = gains
    card = preparation._level_card(leveling.plan(s.saved_stats), arm=leveling.arm_to_train(s))
    rows = {r["id"]: r for r in tracker.build(s, {})}
    assert card["weapon"] == skill
    assert skill in card["train"]["Strength"]
    assert rows["strength"]["how"].startswith(card["train"]["Strength"])
    if skill == "Blunt":
        assert "sword" not in rows["strength"]["how"]
        assert "Blunt first" in rows["blade"]["how"]


@pytest.mark.parametrize("strength,expected,points,done", [
    (7, 8, 4, "open"), (8, 8, 4, "done"), (10, 10, 5, "done"),
])
def test_overdue_cards_show_the_bonus_being_earned(monkeypatch, strength, expected, points, done):
    # nat_01_za_t02484. Endurance and Willpower have already earned +5.
    s = _session(monkeypatch, endurance=20, willpower=14, used=7)
    s.saved_stats["attribute_skill_counts"][0]["Strength"] = strength
    rows = {r["id"]: r for r in tracker.build(s, {})}
    card = rows["strength"]
    assert (card["target"], card["state"], card["goal"]) == (expected, done, f"Strength +{points} this level")
    for name in ("endurance", "willpower"):
        assert rows[name]["target"] == 10 and "+5" in rows[name]["goal"]


@pytest.mark.parametrize("cast,expected", [(True, 3), (False, 2)])
def test_starlight_and_blade_do_not_spend_the_same_major_gains(monkeypatch, cast, expected):
    # One Blade rank after nat_01_za_t02484. Use the last two gains for Illusion or combat.
    s = _session(monkeypatch, endurance=20, willpower=14, used=8)
    s.saved_stats["attribute_skill_counts"][0]["Strength"] = 8
    s.saved_stats["skills"].update({"Blade": 34, "Heavy Armor": 44})
    spell = ("Starlight", "Illusion") if cast else None
    monkeypatch.setattr(tracker.leveling, "finisher",
                        lambda session, attribute=None: None if attribute else spell)
    rows = {r["id"]: r for r in tracker.build(s, {})}
    assert f"On course for level {expected}." in rows["blade"]["how"]
    assert s.saved_stats["skill_advance_count"] == 8


def test_a_guild_member_sleeps_in_the_hall(monkeypatch):
    s = _session(monkeypatch, endurance=10, used=10)
    assert "cleared cave" in tracker.build(s, {})[0]["how"]
    s.saved_stats["faction_ranks"] = {"0002228F": 0}
    how = tracker.build(s, {})[0]["how"]
    assert "In a guild hall, survey bed here" in how and "Choose Endurance" in how


@pytest.mark.parametrize("gold,rank,first", [(532, 29, True), (532, 20, False), (300, 29, False)])
def test_a_better_heal_comes_before_one_more_hammer(monkeypatch, gold, rank, first):
    s = _session(monkeypatch, restoration=rank)
    pack = {"possessions": {"items": [{"id": "0000000F", "count": gold}], "items_complete": True}}
    top = tracker.build(s, pack)[0]
    assert (top["id"] == "heal_spell") is first
    if first:
        assert "Cheydinhal" in top["how"] and "532" in top["how"]


@pytest.mark.parametrize("hammers,worst,strong,state", [
    (4, 60, False, "later"), (2, 60, False, "open"), (0, 95, False, "later"), (0, None, False, "later"),
    (4, 95, True, "open"), (9, 95, True, "later"), (9, 60, True, "later")])
def test_hammers_wait_until_gear_needs_them_or_levels_are_done(monkeypatch, hammers, worst, strong, state):
    s = _session(monkeypatch, hammers=hammers)
    needs = readiness.report(s, {})["needs"]
    needs["health"]["met"], needs["condition"]["have"] = strong, worst
    needs["skills"]["met"] = True
    assert _state(s)["hammers"] == state
    if strong:
        needs["skills"]["met"] = False  # the fights for Blade use hammers up
        assert _state(s)["hammers"] == "later"


@pytest.mark.parametrize("case", [
    "deep", "no_history", "near", "by_lot", "survey", "target", "blocked", "missing", "unsafe", "outside",
])
def test_the_way_out_is_a_live_door_toward_the_exterior(monkeypatch, case):
    from vibqa.play import vision, world

    # Deep room -> entrance hall -> outside. The hall also has a much closer door back inside.
    pos, far = (0, 0, 0), (3153, 0, 0)
    atlas = world.World(
        {1: world._Cell("Deep", None, None), 2: world._Cell("Hall", None, None),
         3: world._Cell("Out", 60, None)}, {}, [
            world._Record(10, 1, "DOOR", "Front", pos, 11, (*pos, 0)),
            world._Record(11, 2, "DOOR", "Back", pos, 10, (*pos, 0)),
            world._Record(12, 2, "DOOR", "Exit", far, 13, (*far, 0)),
            world._Record(13, 3, "DOOR", "Entrance", pos, 12, (*pos, 0)),
            # rt_shara_37 ended at such a one in a tower of Oblivion.
            *(world._Record(14 + k, 2 - k, "DOOR", "Drawn", pos, None, (*pos, 0), leads=(1 + k,))
              for k in (0, 1) if case == "by_lot"),
        ])
    deep = case in {"deep", "no_history"}
    here = 1 if deep else 3 if case == "outside" else 2
    s = _session(monkeypatch)
    s.world = atlas
    s.area_history = [f"{c:08X}" for c in ([3, 2, 1] if deep else [1, 2])] if case != "no_history" else []
    s.name_of = lambda ref, base: "Door"
    s.cur = dict(cell_id=str(here), cflags=int(here != 3), mode=1, pos=pos, nearby=[
        dict(ref=f"{d.ref:08X}", ft=24, pos=d.pos) for d in atlas._by_ref.values()
        if d.cell == here and (case != "missing" or d.ref != 12)])
    if case in {"blocked", "target"}:
        s.cur.update(target=dict(ref="0x0000000C", form_type=24), crime_warning=case == "blocked")
    if case in {"survey", "unsafe"}:
        s.survey_query = "exits"
        s.survey = vision.survey(s, "exits")
        next(h for h in s.survey if h["ref"] == "0000000C")["can_approach"] = case == "survey"
    monkeypatch.setattr(tracker, "build", lambda *args: [
        dict(id="hammers", goal="Hammers", state="open", target=None, have=0, how='fast_travel "Chorrol"')])
    hint = tracker.view(s, s.cur).get("way_out")
    if case in {"outside", "missing", "unsafe", "blocked"}:
        assert hint is None
    elif case == "target":
        assert "activate" in hint and "0000000C" in hint and "survey" not in hint
    elif case == "survey":
        assert "option 0" in hint and "0000000C" in hint
    else:
        assert 'survey "exits"' in hint
        assert ("0000000A" if deep else "0000000C") in hint


@pytest.mark.parametrize("gold,missing,first", [
    (179, "shield", True), (40, "shield", False), (179, "head", False)])
def test_a_better_shield_is_bought_before_the_next_fight(monkeypatch, gold, missing, first):
    from vibqa.play import chores

    s = _session(monkeypatch)
    monkeypatch.setattr(chores, "shield_ready", lambda session: False)
    readiness.report(s, {})["needs"]["gear"]["missing"] = {missing: "Fur Shield"}
    pack = {"possessions": {"items": [{"id": "0000000F", "count": gold}], "items_complete": True}}
    rows = tracker.build(s, pack)
    top = rows[0]
    assert (top["id"] == "armor" and "shield" in top["goal"]) is first
    assert not first or next(r for r in rows if r["id"] == "hammers")["state"] == "later"
    assert not first or "Rasheda" in top["how"]


@pytest.mark.parametrize("level,whole,buy", [(2, True, False), (2, False, True), (3, True, True)])
def test_steel_shields_are_for_sale_from_level_three(monkeypatch, level, whole, buy):
    from vibqa.play import chores, preparation

    s = _session(monkeypatch)
    s.saved_stats["level"] = level
    monkeypatch.setattr(chores, "shield_ready", lambda session: whole)
    needs = {"gear": {"missing": {"shield": "Fur Shield"}}}
    assert preparation.wants_shield(s, needs, 200) is buy
    needs["gear"]["missing"]["shield"] = "Iron Shield"
    assert preparation.wants_shield(s, needs, 200) is (not whole)


@pytest.mark.parametrize("heavy,mends", [(True, "Iron Shield"), (False, None)])
def test_a_broken_iron_shield_is_mended_not_replaced(monkeypatch, heavy, mends):
    from vibqa.play import apparel, preparation

    s = _session(monkeypatch)
    s.apparel = apparel.Catalog({"000000A1": apparel.Piece("Iron Shield", 1 << 13, 12.0, 12.0, False, heavy)})
    s.broken_items = {"000000A1"}
    s.cur = {"possessions": {"items": [{"id": "000000A1", "equipped": False}]}}
    assert preparation.mendable_shield(s) == mends
    needs = {"gear": {"missing": {"shield": "Fur Shield"}}}
    assert preparation.wants_shield(s, needs, 300) is (not heavy)


def test_a_smith_mends_cheap_gear_and_hammers_the_steel():
    from vibqa.play import apparel, preparation

    ids = {"000000A1": ("Iron Shield", 1 << 13, 45, 100), "000000A2": ("Steel Cuirass", 4, 180, 200),
           "000000A3": ("Iron Gauntlets", 1 << 4, 25, 100), "000000A4": ("Steel Boots", 1 << 5, 50, 100)}
    s = SimpleNamespace(
        apparel=apparel.Catalog({
            f: apparel.Piece(n, m, 5.0, 5.0, False, True) for f, (n, m, _, _) in ids.items()}),
        commerce={f: {"name": n, "base_value": v} for f, (n, _, v, _) in ids.items()},
        training=SimpleNamespace(durability={
            f: ("ARMO", n, top, False) for f, (n, _, _, top) in ids.items()}),
        broken_items={"000000A1"}, saved_wear={"000000A2": 80.0, "000000A3": 20.0, "000000A4": 95.0},
        cur={"possessions": {"items": [dict(id=f, equipped=f != "000000A1") for f in ids]}})
    smith, own = preparation.mending(s)
    assert smith == [(18, "Iron Gauntlets"), (40, "Iron Shield")]
    assert own == [(97, "Steel Cuirass")]  # too dear for the smith, and the boots are sound
    assert preparation.mending(s, sound=100)[0][0] == (2, "Steel Boots")  # with the list open it is no trip


def test_a_new_shield_shop_reopens_the_armor_goal_and_goes_first(monkeypatch):
    # nat_01_zzr: the goal was parked for searching bodies, so 846 gold went past every smith.
    s = _session(monkeypatch)
    s.cur = {"possessions": {"items": [{"id": "0000000F", "name": "Gold", "count": 846}]}}
    needs = readiness.report(s, {})["needs"]
    needs["gear"]["missing"] = {"shield": "Iron Shield"}
    needs["heal_spell"]["met"] = True
    shops = iter(["first smith. ", "first smith. ", "second smith. ", ""])
    monkeypatch.setattr(tracker, "_shield_shop", lambda *a: next(shops))
    rows = tracker.build(s, {})
    assert rows[0]["id"] == "armor" and "first smith" in rows[0]["how"]
    book = tracker.memory(s)
    book["rest"]["armor"] = book["count"] + 40
    assert _state(s)["armor"] == "later"  # the same errand stays parked
    assert _state(s)["armor"] == "open"


@pytest.mark.parametrize("hour,said", [(1.0, "wait_hour with until 9"), (12.0, "if you are not there")])
def test_the_shield_errand_knows_when_shops_are_shut(hour, said):
    s = SimpleNamespace(cur={"game_hour": hour}, _stash={}, saved_stats=None)
    how = tracker._shield_shop(s, {"shield": "Iron Shield"}, 846)
    assert "Agnete" in how and said in how
    market._prices(s)["shield"] = 900  # what a shop really asked counts, not the guess
    assert not tracker._shield_shop(s, {"shield": "Iron Shield"}, 846)
    assert not tracker._shield_shop(s, {"shield": "Iron Shield", "head": "empty"}, 846)


@pytest.mark.parametrize("hour,region,near,action", [
    (6.0, "Skingrad", False, {"type": "wait_hour", "until": 9}),
    (6.0, "Chorrol", False, {"type": "travel", "query": "Agnete the Pickled"}),
    (10.0, "Skingrad", False, {"type": "travel", "query": "Agnete the Pickled"}),
    (10.0, "Skingrad", True, {"type": "ask", "ref": "00000B01"})])
def test_the_shield_errand_is_offered_one_real_step_at_a_time(
        monkeypatch, hour, region, near, action):
    from vibqa.play import curiosity, preparation

    obs = {"mode": 1, "game_hour": hour, "cell_id": "0x00000001", "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0]}
    monkeypatch.setattr(curiosity, "unasked", lambda session, known: [
        {"ref": "00000B01", "name": "Agnete the Pickled"}] if near else [])
    s = SimpleNamespace(cur=obs, _stash={}, saved_stats=None, world=SimpleNamespace(region=lambda c: region))
    needs = {"gear": {"missing": {"shield": "Iron Shield"}}}
    assert preparation._shield_errand(s, obs, needs, 846)[1] == action
    assert preparation._shield_errand(s, obs, needs, 100) is None


def test_a_disease_is_cured_before_the_last_packing(monkeypatch):
    # nat_01_zzzh: 97 percent ready with Blood Lung and Helljoint, on its way to pack for Kvatch.
    from vibqa.play import care, preparation

    s = _session(monkeypatch)
    s.magic, s._stash = SimpleNamespace(), {}
    for name, row in readiness.report(s, {})["needs"].items():
        row["met"] = name != "weight"
    sick = {"diseases": ["Blood lung", "Helljoint"]}
    monkeypatch.setattr(care, "conditions", lambda obs, magic: sick)
    rows = {r["id"]: r for r in tracker.build(s, {})}
    first = next(r["id"] for r in tracker.build(s, {}) if r["state"] == "open")
    assert first == "cure" and "Altar of the Nine" in rows["cure"]["how"]
    assert rows["weight"]["state"] == "later"
    s._stash.update(hours=10.0, blessing=17.0)  # prayed at five in the afternoon, sick again since
    cure = next(r for r in tracker.build(s, {}) if r["id"] == "cure")
    assert cure["state"] == "later" and "in 7 hours" in cure["why"]
    s._stash.update(wicked=len(getattr(s, "completed_quests", None) or ()))  # it says "wicked one!"
    cure = next(r for r in tracker.build(s, {}) if r["id"] == "cure")
    assert cure["state"] == "open" and "turned you away" in cure["how"] and "Stendarr" not in cure["how"]
    s._stash.clear()
    sick.clear()
    rows = {r["id"]: r for r in tracker.build(s, {})}
    assert "cure" not in rows and rows["weight"]["state"] == "open"
    assert preparation.only_weight(readiness.report(s, {}))


def test_a_newcomer_joins_both_guilds_first(monkeypatch):
    s = _session(monkeypatch)
    assert "guilds" not in _state(s)  # the save did not say: no guess
    s.saved_stats["faction_ranks"] = {}
    first = tracker.build(s, {"game_hour": 12.0})[0]
    assert first["id"] == "guilds" and first["have"] == 0
    assert "Vilena Donton" in first["how"] and "Teekeeus" in first["how"] and "wait_hour" not in first["how"]
    assert "wait_hour with until 9" in tracker.build(s, {"game_hour": 23.0})[0]["how"]
    s.saved_stats["faction_ranks"] = {"00022296": 0}
    one = next(r for r in tracker.build(s, {}) if r["id"] == "guilds")
    assert one["have"] == 1 and "Teekeeus" not in one["how"]
    s.saved_stats["faction_ranks"]["0002228F"] = 0
    assert _state(s)["guilds"] == "done"
    assert tracker.serve(s, {"type": "ask"}, "guilds") == "guilds"


@pytest.mark.parametrize("steel, crowded", [(0, False), (5, True)])
def test_a_crowded_lair_waits_for_armor(monkeypatch, steel, crowded):
    from vibqa.play import foes, outings

    s = _session(monkeypatch)
    s.world, s.lairs = SimpleNamespace(_edges={}), {1: {"Bandit": 9}, 2: {"Bandit": 3}}
    s.cur = {"cell_id": "0x5", "pos": [0, 0, 0], "interior": False}
    monkeypatch.setattr(outings, "_wilderness_landings", lambda *a: [([0, 0, 0], None)])
    monkeypatch.setattr(readiness, "gear", lambda session, obs: {str(n): {"ok": n < steel} for n in range(7)})
    seen = {}

    def nearest(world, rooms, pos, *, skip, limit):
        seen["skip"] = skip
        return []

    monkeypatch.setattr(foes, "nearest", nearest)
    tracker.lair(s)
    assert (1 not in seen["skip"]) is crowded and 2 not in seen["skip"]


@pytest.mark.parametrize("behind", [False, True])
def test_behind_an_oblivion_gate_the_level_waits(monkeypatch, behind):
    """rt_shara_38 stood in the tower with the Sigil Stone, and left it to sleep in Chorrol."""
    s = _session(monkeypatch, used=10)
    s.world = SimpleNamespace(behind_gate=lambda cell: behind)
    row = next(r for r in tracker.build(s, {}) if r["id"] == "level_up")
    assert row["state"] == ("later" if behind else "open")
    assert ("Sigil Stone" in row.get("why", "")) is behind and ("sleep now" in row["goal"]) is not behind


def test_afoot_keeps_live_external_target_and_done_chores_do_not_hide_quest_stall(monkeypatch):
    # AI-1087: inside Swampy Cave, afoot must keep live QSTA target guidance and tell her to leave the cave;
    # incidental gather/repair calls that map to done goals must still count against quest stall budget.
    from vibqa.play import afoot, quest_spots, quest_targets, talk

    s = _session(monkeypatch)
    s.cur = {"cell_id": "0x0000BE59", "cflags": 1, "nearby": []}
    s.world = SimpleNamespace(region=lambda _c: "", place=lambda _c: "Swampy Cave")
    monkeypatch.setattr(afoot, "quest", lambda session, obs: {
        "title": "Mystery at Harlun's Watch", "entry": "Clear out all the remaining trolls."})
    monkeypatch.setattr(quest_spots, "in_here", lambda session: [])
    monkeypatch.setattr(
        quest_targets, "people", lambda session, title: [("Drarana Thelis", "Harlun's Watch")])
    monkeypatch.setattr(quest_targets, "how", lambda session, title: "It points at Drarana Thelis now.")
    monkeypatch.setattr(talk, "open_quests", lambda session: [])
    monkeypatch.setattr(talk, "leads", lambda session: [])

    rows = {r["id"]: r for r in tracker.build(s, s.cur)}
    assert "It points at Drarana Thelis now" in rows["quests"]["how"]
    assert "leave here and go to them" in rows["quests"]["how"]

    # Mark alchemy as already done; serving `gather` under a `quests` plan falls back to tracking `quests`.
    s.saved_stats["skills"]["Alchemy"] = 40
    for _ in range(5):
        tracker.serve(s, {"type": "gather"}, "quests")
        tracker.view(s, s.cur)
    assert tracker.memory(s)["spent"]["quests"]["n"] == 5
    assert isinstance(tracker.need_key(s, s.cur), tuple)
