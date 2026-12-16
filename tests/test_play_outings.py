from types import SimpleNamespace

import pytest

from vibqa.play import opportunities, outings, session, vision, world


class Sites:
    def __init__(self):
        self.cells = {1: world._Cell("Wild", 0x3C, (0, 0)), 2: world._Cell("Town", 88, (0, 0))}
        self.records = []

    def pair(self, outside, inside, x):
        ref = 1000 + len(self.records)
        self.records.extend([
            world._Record(ref, outside, "DOOR", "Door", (x, 0, 0), ref + 1),
            world._Record(ref + 1, inside, "DOOR", "Exit", (0, 0, 0), ref),
        ])
        return ref

    def add(self, name, x, spawns, *, outside=1, landmark=True, containers=True):
        room = 100 + len(self.cells)
        self.cells[room] = world._Cell(name, None, None)
        door = self.pair(outside, room, x)
        if landmark:
            self.records.append(world._Record(door + 5000, outside, "PLACE", name, (x, 0, 0)))
        self.records.extend(
            world._Record(door + 2000 + i, room, kind, "Spawn", (sx, 0, 0))
            for i, (kind, sx) in enumerate(spawns)
        )
        if containers:
            self.records.append(world._Record(door + 3000, room, "CONT", "Chest", (150, 0, 0)))
        return room, door

    def session(self, cell=1):
        return SimpleNamespace(
            world=world.World(self.cells, {}, self.records),
            cur={"cell_id": f"{cell:08X}", "pos": [0, 0, 0]},
        )


@pytest.mark.parametrize("size", [12, 16])
def test_mapped_locks_require_a_recognized_record_and_exclude_keys(size):
    assert world._lock_hint(bytes([20]) + bytes(size - 1))
    assert world._lock_hint(bytes(size - 4) + bytes([4, 0, 0, 0]))
    assert not world._lock_hint(bytes(size))
    assert not world._lock_hint(bytes([255]) + bytes(size - 1))
    assert not world._lock_hint(bytes([20, 0, 0, 0, 1]) + bytes(size - 5))
    assert not world._lock_hint(bytes([20]) + bytes(size - 2))


def test_outing_and_room_survey_share_limited_lock_evidence():
    sites = Sites()
    room, door = sites.add("Deep Mine", 300, [("CREA", 2000)])
    ref = door + 3000
    sites.records[-1] = sites.records[-1]._replace(mapped_lock=True)
    sites.records.append(world._Record(60001, room, "CONT", "Barrel", (2, 0, 0)))
    sites.records.append(world._Record(60002, 1, "CONT", "Outside", (1, 0, 0), mapped_lock=True))
    s = sites.session()
    outing = outings.query(s)["outings"][0]
    assert outing["mapped_lock_leads"] == 1 and outing["mapped_containers_in_entry_cell"] == 2
    assert outing["survey_inside"] == "locks"
    s.world._owners[f"{room:08X}"] = [12, 0]
    assert "mapped_lock_leads" not in outings.query(s)["outings"][0]

    s = sites.session(room)
    cell, fid = s.cur["cell_id"], f"{ref:08X}"
    hits = vision.compact(vision.survey(s, "locks"))
    assert len(hits) == 1 and hits[0]["name"] == "Chest" and hits[0]["static"]
    assert "ref" not in hits[0] and "crime_warning" not in hits[0]
    s.cur["nearby"] = [dict(ft=23, ref=fid, base="B0", pos=[17, 0, 0])]
    s.name_of = lambda ref, base: "Live chest"
    live, = vision.compact(vision.survey(s, "locked containers"))
    assert live["ref"] == fid and live["dist"] == 17 and "verify" in live["mapped_lock"].lower()
    s.cur.update(target=dict(ref=fid, form_type=23), crime_warning=True)
    assert not vision.survey(s, "locks")
    s.cur.update(crime_warning=False)
    s.progress = SimpleNamespace(opened=[(cell, fid)])
    assert not vision.survey(s, "locks")
    s.progress.opened.clear()
    s.world._owners[fid] = None
    assert not vision.survey(s, "locks")


def test_exploration_is_a_query_and_never_selects_an_entrance():
    sites = Sites()
    s = sites.session()
    action = dict(type="consult", topic="opportunities", query="explore")
    assert session.PlaySession._skill_for(s, action)()["outcome"] == "no_match"
    sites.add("Open Mine", 2000, [("LVLC", 2000)])
    s = sites.session()
    reply = session.PlaySession._skill_for(s, action)()
    assert reply["frames"] == reply["steps"] == 0
    assert reply["outings"][0]["place"] == "Open Mine"
    assert not hasattr(s, "survey_query")


def test_short_wilderness_options_prefer_less_exposed_entries_and_deduplicate():
    sites = Sites()
    sites.add("Cluster Cave", 200, [("CREA", 100), ("LVLC", 200)])
    room, _ = sites.add("Open Mine", 2000, [("LVLC", 2000)])
    sites.pair(1, room, 4000)
    sites.add("Other Fort", 2500, [("CREA", 2000)])
    sites.add("Fourth Cave", 10000, [("CREA", 2500)])
    session = sites.session()
    result = outings.query(session)
    assert result["distance_units"] == "game units"
    assert [row["place"] for row in result["outings"]] == ["Open Mine", "Other Fort", "Cluster Cave"]
    first, _, third = result["outings"]
    assert first["estimated_walk_to_entrance"] == 2000
    assert first["mapped_spawns_near_entry"] == 0
    assert third["mapped_spawns_near_entry"] == 2
    assert first["survey"] == "path to Door to Open Mine"
    matches = session.world.search(first["survey"].removeprefix("path to "), "1", [0, 0, 0])
    assert matches[0]["type"] == "DOOR"
    assert "Verify live" in result["source"]
    assert all("ref" not in row for row in result["outings"])


def test_excludes_places_without_wilderness_entrance_or_exploration_evidence():
    sites = Sites()
    sites.add("Town Cave", 100, [("CREA", 120)], outside=2)
    sites.add("Small House", 200, [("CREA", 120)])
    sites.add("Unmapped Cave", 300, [("CREA", 120)], landmark=False)
    sites.add("Empty Mine", 400, [("NPC_", 120)])
    sites.add("No Chest Cave", 500, [("CREA", 120)], containers=False)
    room, door = sites.add("One Way Cave", 600, [("CREA", 120)])
    i = next(i for i, row in enumerate(sites.records) if row.ref == door + 1 and row.cell == room)
    sites.records[i] = sites.records[i]._replace(link=None)
    sites.add("Distant Mine", 100000, [("CREA", 120)])
    assert outings.query(sites.session()) == {}


def test_from_an_interior_counts_the_walk_through_town_to_the_wilderness():
    sites = Sites()
    inn, _ = sites.add("Town Inn", 100, [], outside=2)
    sites.pair(2, 1, 300)
    sites.add("Deep Mine", 1000, [("CREA", 2000)])
    assert outings.query(sites.session(inn))["outings"][0]["estimated_walk_to_entrance"] == 1200
    unlinked, _ = sites.add("Unlinked Inn", 0, [], outside=2)
    sites.records = [row for row in sites.records if row.cell != unlinked]
    assert outings.query(sites.session(unlinked)) == {}


@pytest.mark.parametrize("history_source", ["area_history", "turns"])
def test_recent_visits_and_observed_warnings_leave_fresh_sites(history_source):
    sites = Sites()
    room, _ = sites.add("Visited Cave", 100, [("CREA", 120)])
    _, warned = sites.add("Closed Mine", 200, [("CREA", 120)])
    sites.add("New Fort", 300, [("CREA", 120)])
    session = sites.session()
    raw = f"{room:08X}"
    if history_source == "area_history":
        session.area_history = [raw]
    else:
        session.turns = [{"after": {"cell_id": raw}}]
    session.progress = SimpleNamespace(access_warnings={f"{warned:08X}": "DOOR"})
    assert [row["place"] for row in outings.query(session)["outings"]] == ["New Fort"]
    session.cur.update(target={"ref": f"{warned:08X}", "form_type": 24}, crime_warning=False)
    assert [row["place"] for row in outings.query(session)["outings"]] == ["Closed Mine", "New Fort"]


def test_named_landmark_with_linked_rooms_can_use_an_unqualified_place_name():
    sites = Sites()
    room, _ = sites.add("Ayleid Name", 500, [("CREA", 100)])
    sites.cells[room + 100] = world._Cell("Deeper rooms", None, None)
    sites.pair(room, room + 100, 300)
    result = outings.query(sites.session())
    assert result["outings"][0]["place"] == "Ayleid Name"


def test_one_scouting_option_when_comparing_plans_or_browsing_general_jobs(monkeypatch):
    sites = Sites()
    assert not opportunities.field_option(sites.session())
    sites.add("First Cave", 1000, [("CREA", 2000)])
    sites.add("Second Cave", 2000, [("CREA", 2000)])
    game = sites.session()
    game.training_focus = ("Agility", "Strength", "Endurance")
    game.quest_catalog, game.completed_quests = {}, []
    monkeypatch.setattr(opportunities.focus_options, "compare", lambda s: {"options": []})
    for row in (opportunities.query(game, "compare"), opportunities.jobs(game, "", 1)):
        assert row["scouting_option"]["place"] == "First Cave"
        assert "Second Cave" not in str(row)
    assert "scouting_option" not in opportunities.jobs(game, "Chorrol", 1)
    assert "scouting_option" not in opportunities.jobs(game, "", 2)
    game.training_focus = ()
    assert "scouting_option" not in opportunities.jobs(game, "", 1)


def test_interview_guides_are_searchable_but_do_not_claim_a_quest_state():
    reunion = opportunities.job_passage("Separated at Birth after travel", None)
    assert "without interrupting" in reunion["instruction"] and "up front" in reunion["instruction"]
    castle = opportunities.job_passage("Canvas the Castle interviews", None)
    assert "trap door" in castle["instruction"] and "Gather Clues" in castle["instruction"]
    assert "journal" not in castle and opportunities.job_passage("unlisted errand", None) is None
