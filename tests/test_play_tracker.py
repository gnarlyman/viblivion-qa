"""AI-364: goals come from game data, and the first one shown is the one being worked on."""

from types import SimpleNamespace

import pytest

from vibqa.play import market, readiness, tracker


def _need(have, target, met=False, **extra):
    return dict(have=have, target=target, met=met, share=0.0, **extra)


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
    assert state["potions"] == state["heal_spell"] == "later" and state["willpower"] == "done"
    assert state["blade"] == state["heavy_armor"] == "open"  # major gains left to spend on the targets
    assert "finish_level" not in state


def test_one_major_gain_before_the_end_the_missing_gains_come_first(monkeypatch):
    s = _session(monkeypatch, endurance=8, used=9)
    rows = {r["id"]: r for r in tracker.build(s, {})}
    assert rows["blade"]["state"] == "later" and "minor gains come first" in rows["blade"]["why"]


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


def test_storage_reentry_keeps_the_test_open_until_the_probe_is_seen(monkeypatch):
    s = _session(monkeypatch)
    box = dict(state="testing", hours_away=72, due=False)
    stash = {"containers": {"00024B4B": box}}
    assert "storage" in tracker.view(s, {}, stash)["later"]
    box["due"] = True
    assert "storage" in {row["id"] for row in tracker.view(s, {}, stash)["open"]}
    del box["hours_away"]  # re-entry into the tower stops the absence clock
    rows = {row["id"]: row for row in tracker.view(s, {}, stash)["open"]}
    assert "00024B4B" in rows["storage"]["how"]
    box["state"] = "trusted"
    assert "storage" in tracker.view(s, {}, stash)["done"]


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
    names = {f: x.name for f, x in (*s.apparel.by_id.items(), *s.apparel.weapons.items())}
    s.name_of = lambda ref, base: names.get(base)
    monkeypatch.setattr(tracker, "lair", lambda session: {
        "place": "Broken Promises Cave", "distance": 20000, "foes": {"Bandit": 9}, "survey": "path"})
    tracker.memory(s)["lairs"] = {str(n): 0.0 for n in range(lairs)}
    items = [dict(id="0000000F", ft=27, count=gold)]
    items += [dict(id=f, ft=20, count=1) for f in (*broken, *carried)]
    rows = tracker.build(s, {"possessions": {"items_complete": True, "items": items}})
    return "last resort" in next(r["how"] for r in rows if r["id"] == "hammers")


@pytest.mark.parametrize("broken,extra,buy", [
    (["00000A01"], dict(lairs=2), True),  # the only shield, two lairs searched for nothing
    (["00000A01"], dict(lairs=0), False),  # bandits close by come first
    (["00000A01"], dict(lairs=2, carried=["00000A02"]), False),  # replaced already (nat_01_r)
    (["00000A03"], dict(lairs=2), False),  # light boots
    (["00000B01"], dict(lairs=2), True), (["00000B01"], dict(lairs=2, carried=["00000B02"]), False),
    (["00000A01"], dict(lairs=2, gold=10), False), (["00000A01"], dict(lairs=2, held=2), False)])
def test_hammers_are_bought_only_for_gear_that_is_really_missed(monkeypatch, broken, extra, buy):
    assert _hammers(monkeypatch, broken, **extra) is buy


def test_free_gear_in_a_town_comes_before_a_fight_for_it(monkeypatch):
    from vibqa.play import free_gear

    s = _session(monkeypatch)
    assert tracker.build(s, {})[0]["id"] != "armor"
    row = {"place": "2nd Floor", "city": "Leyawiin", "guild": True, "things": ["Steel Cuirass"]}
    monkeypatch.setattr(free_gear, "offers", lambda session, limit=3: [row])
    first = tracker.build(s, {})[0]
    assert first["id"] == "armor" and 'fast_travel "Leyawiin"' in first["how"]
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


def test_carry_weight_waits_when_all_of_the_load_is_in_use(monkeypatch):
    s = _session(monkeypatch)
    monkeypatch.setattr(market, "spare", lambda session: [(3.0, "Club")])
    rows = {r["id"]: r for r in tracker.build(s, {})}
    assert rows["weight"]["state"] == "later" and "Strength" in rows["weight"]["why"]
    monkeypatch.setattr(market, "spare", lambda session: [(35.0, "Iron Cuirass"), (3.0, "Club")])
    rows = {r["id"]: r for r in tracker.build(s, {})}
    assert rows["weight"]["state"] == "open" and "Iron Cuirass (35)" in rows["weight"]["how"]
