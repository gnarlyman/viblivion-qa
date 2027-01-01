"""Unit tests for Track 3B: quest discovery, stage-0 starters, parking fixes, fences & anti-slop."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from tests.test_play_world import _full, _group, _rec, _sub
from vibqa.play import (
    alignment,
    commerce,
    dialogue_gates,
    market,
    opportunities,
    quest_guide,
    quest_log,
    quest_spots,
    sought,
    talk,
    town_exploration,
    tracker,
    world,
)
from vibqa.play import protocol as P


def _base_session(**extra):
    defaults = dict(
        id="track3b_test",
        cur={"cell_id": "00000001", "pos": [0.0, 0.0, 0.0], "game_hour": 12.0,
             "possessions": {"items_complete": True, "items": [{"id": "0000000F", "ft": 27, "count": 500}]}},
        saved_stats={"level": 1, "skills": {}, "faction_ranks": {}},
        saved_journal=None,
        quest_catalog={},
        quest_updates=quest_log.Updates(),
        completed_quests=[],
        training_focus=(),
        alignment=alignment.parse("lawful_good"),
        world=None,
        magic=None,
        _stash={},
        name_of=lambda ref, base: None,
    )
    defaults.update(extra)
    return SimpleNamespace(**defaults)


def test_quest_leads_arcane_university_daedric_db_tg_trainers_houses_and_arena(monkeypatch):
    # Good level 1: no DB, no TG, no high-level Daedric, no Master Trainers, no Houses.
    s_low = _base_session(alignment=alignment.parse("lawful_good"))
    titles_low = {c["title"] for c in opportunities.quest_leads(s_low)}
    assert "A Knife in the Dark" not in titles_low
    assert "Whodunit?" not in titles_low
    assert "Finding the Thieves Guild" not in titles_low
    assert "Expelled from the Fighters Guild" not in titles_low
    assert "Mages Guild Suspension" not in titles_low
    assert "Blood Price" not in titles_low
    assert "Boethia" not in titles_low  # level 20
    assert "Ulterior Motives" not in titles_low  # MG08 not done
    assert "Blade Training" not in titles_low  # skill < 70
    assert "Buy a house in the Imperial City" not in titles_low  # gold < 2 * 2000

    # Evil level 20 with MG08 done, Blade 75, 50,000 gold, healing potion.
    s_high = _base_session(
        alignment=alignment.parse("chaotic_evil"),
        saved_stats={
            "level": 20,
            "skills": {"Blade": 75, "Sneak": 50},
            "faction_ranks": {commerce.THIEVES_GUILD_FACTION: 0},
        },
        saved_journal=quest_log.SavedJournal((), 0, done=frozenset({0x34E14})),
        cur={
            "cell_id": "00000001", "pos": [0.0, 0.0, 0.0], "game_hour": 12.0,
            "possessions": {"items_complete": True, "items": [
                {"id": "0000000F", "ft": 27, "count": 50000},
                {"id": "00009200", "ft": 40, "count": 3},
            ]},
        },
        magic=SimpleNamespace(describe=lambda fid: {"name": "Potion of Healing", "kind": "potion",
                                                    "effects": [{"effect": "Restore Health"}]}),
    )
    leads = {c["title"]: c for c in opportunities.quest_leads(s_high)}
    assert "A Knife in the Dark" in leads
    assert "Lucien Lachance" in leads["A Knife in the Dark"]["start"]
    assert "Finding the Thieves Guild" in leads
    assert "Gray Fox" in leads["Finding the Thieves Guild"]["start"]
    assert "Ulterior Motives" in leads
    assert "Raminus Polus" in leads["Ulterior Motives"]["start"]
    assert "Azura" in leads
    assert "Glow Dust" in leads["Azura"]["offering"]
    assert "dawn" in leads["Azura"]["time_window"].casefold()
    assert "Mephala" in leads
    assert "Nightshade" in leads["Mephala"]["offering"]
    assert "midnight" in leads["Mephala"]["time_window"].casefold()
    assert "Boethia" in leads and "Daedra Heart" in leads["Boethia"]["offering"]
    assert "Hermaeus Mora" not in leads  # awaits the other 14 shrines
    assert "Blade Training" in leads
    with monkeypatch.context() as m:  # whoever begins it is dead or switched off
        m.setattr(quest_guide.whereabouts, "not_in_world", lambda _, name: name in ("Rhano", "Sherina"))
        assert {*leads} - {c["title"] for c in opportunities.quest_leads(s_high)} == {"Blade Training"}
    assert "Buy a house in the Imperial City" in leads
    assert "Buying a house in Skingrad" in leads
    assert "Fatal without instant healing" not in leads["The Arena"]["risk"]

    # Arena card in jobs() also drops the fearful warning at level 5+ with healing.
    arena_jobs = opportunities.jobs(s_high, "The Arena")["jobs"]
    assert arena_jobs and arena_jobs[0]["title"] == "The Arena"
    assert "Fatal without instant healing" not in arena_jobs[0]["risk"]


def test_who_owns_a_house_is_not_sent_to_buy_another(monkeypatch):
    """Mograsha had one, and fought in the Arena for the gold for a second (AI-1228)."""
    rich = [{"id": "0000000F", "ft": 27, "count": 90000}]
    s = _base_session(cur={"cell_id": "00000001", "pos": [0.0, 0.0, 0.0], "game_hour": 12.0,
                           "possessions": {"items_complete": True, "items": rich}})
    for owned, offered in (([], True), ([{"name": "My Imperial City House", "has_storage": False}], False)):
        monkeypatch.setattr(opportunities.housing, "status", lambda s, owned=owned: owned)
        leads = [c for c in opportunities.quest_leads(s) if c["line"] == "Houses"]
        assert bool(leads) is offered


def test_stage_zero_and_startquest_topics_survive_town_topic_filtering(tmp_path: Path):
    def script(text: str) -> bytes:
        return _sub(b"SCTX", text.encode("cp1252"))

    arena_q, tg_q, db_q = 0x9001, 0x9002, 0x9003
    path = tmp_path / "Starters.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"QUST",
                 _rec(b"QUST", arena_q, _sub(b"EDID", b"ArenaDialogue\0")),
                 _rec(b"QUST", tg_q, _sub(b"EDID", b"TG01BestThief\0")),
                 _rec(b"QUST", db_q, _sub(b"EDID", b"Dark01Knife\0")))
        + _group(0, b"DIAL",
                 _rec(b"DIAL", 101, _full("Arena")),
                 _group(7, 101, _rec(b"INFO", 201, script("SetStage ArenaDialogue 10"))),
                 _rec(b"DIAL", 102, _full("Thieves Guild")),
                 _group(7, 102, _rec(b"INFO", 202, script("StartQuest TG01BestThief"))),
                 _rec(b"DIAL", 103, _full("Dark Brotherhood")),
                 _group(7, 103, _rec(b"INFO", 203, script("StartQuest Dark01Knife"))))
    )
    dialogue_gates._catalog.cache_clear()
    gates = dialogue_gates.catalog(path)
    assert gates.starts_quest("Owyn", "Arena") == arena_q
    assert gates.starts_quest("Anyone", "Thieves Guild") == tg_q
    assert gates.starts_quest("Anyone", "Dark Brotherhood") == db_q

    catalog = {
        arena_q: quest_log.Quest("The Arena", ()),
        tg_q: quest_log.Quest("Finding the Thieves Guild", ()),
        db_q: quest_log.Quest("A Knife in the Dark", ()),
    }
    s_good = _base_session(
        dialogue_gates=gates,
        quest_catalog=catalog,
        quest_sides={tg_q: alignment.THIEVES, db_q: alignment.EVIL},
        alignment=alignment.parse("lawful_good"),
    )
    menu = {
        "kind": "dialogue", "text": ["Owyn"],
        "options": [
            {"i": 0, "label": "Arena"},
            {"i": 1, "label": "Thieves Guild"},
            {"i": 2, "label": "Dark Brotherhood"},
            {"i": 3, "label": "Goodbye"},
        ],
    }
    opportunities.annotate_work_topics(s_good, menu)
    by_label = {o["label"]: o for o in menu["options"]}
    assert by_label["Arena"]["moves_quest"] == "The Arena"
    assert "moves_quest" not in by_label["Thieves Guild"]  # lawful refuses TG
    assert "moves_quest" not in by_label["Dark Brotherhood"]  # good refuses DB
    assert by_label["Goodbye"]["ask_first"] == ["Arena"]

    # talk.topics preserves "Arena" even though it's not excluded, and preserves aligned TG/DB starters.
    s_evil = _base_session(
        dialogue_gates=gates,
        quest_catalog=catalog,
        quest_sides={tg_q: alignment.THIEVES, db_q: alignment.EVIL},
        alignment=alignment.parse("chaotic_evil"),
        progress=SimpleNamespace(curiosity=SimpleNamespace(_answers={}, choices=set())),
    )
    picked_labels = [r["label"] for r in talk.topics(s_evil, menu, "00000001", set())]
    assert "Thieves Guild" in picked_labels
    assert "Dark Brotherhood" in picked_labels
    assert "Arena" in picked_labels
    assert talk.refused_offer(s_good, menu, "Dark Brotherhood")[0] == "A Knife in the Dark"
    assert talk.refused_offer(s_good, menu, "Thieves Guild")[0] == "Finding the Thieves Guild"
    assert talk.refused_offer(s_good, menu, "Arena") is None


def test_thieves_guild_fence_routing_in_commerce_and_market(monkeypatch):
    prices = {"00000001": dict(name="Silver Cup", type="MISC", base_value=50, weight=1.0,
                               enchanted=False, scripted=False)}
    s = _base_session(
        commerce=prices,
        saved_stats={"level": 5, "skills": {}, "faction_ranks": {commerce.THIEVES_GUILD_FACTION: 0}},
        cur={
            "mode": 1, "cell_id": "00000001", "pos": [0.0, 0.0, 0.0],
            "possessions": {"items_complete": True, "items": [
                {"id": "00000001", "ft": 27, "count": 1, "equipped": False, "stolen": True},
            ]},
        },
        name_of=lambda ref, base: "Silver Cup" if base == "00000001" else None,
        world=SimpleNamespace(providers={}, also_buy=lambda b: set()),
    )
    assessed = commerce.assess(s)
    assert assessed["rows"][0]["stolen"] is True
    assert assessed["rows"][0]["buyer"] == "thieves guild fence"
    assert assessed["buyer_terms"] == ["thieves guild fence"]
    queried = commerce.query(s, {"query": ""})
    assert queried["possible_buyers"][0]["name"] == "Ongar the World-Weary"
    assert queried["possible_buyers"][0]["fence"] is True

    monkeypatch.setattr(market, "unused", lambda session: {
        "Silver Cup": {"why": "spare", "count": 1, "buyer": "thieves guild fence",
                       "weight": 1.0, "value": 50, "stolen": True},
    })
    assert "Ongar the World-Weary" in market.advice(s)
    assert "Ordinary merchants" in market.advice(s)

    # Selling to an ordinary merchant skips stolen goods without blacklisting them.
    monkeypatch.setattr(market.loot, "_menu", lambda session: {
        "kind": "container", "showing": "inventory",
        "barter": {"your_gold": 100, "merchant_gold": 500},
        "text": ["Sell All", "500", "Seed-Neeus", "100"], "options": [],
    })
    res = market.sell(s)
    assert res["outcome"] == "nothing_to_sell"
    assert res["needs_fence"] == ["Silver Cup"]
    assert "Seed-Neeus" not in market.refusals(s)


def test_daytime_civic_venues_in_town_exploration():
    cells = {
        1: world._Cell("Street", 75, (0, 0)),
        2: world._Cell("Castle Chorrol Great Hall", None, None),
        3: world._Cell("Chapel of Dibella", None, None),
        4: world._Cell("Arena Bloodworks", None, None),
        5: world._Cell("Private Bedroom", None, None),
        6: world._Cell("Dark Brotherhood Sanctuary", None, None),
    }
    records = []
    for cid in range(2, 7):
        door, back = 10 * cid, 10 * cid + 1
        records.extend([
            world._Record(door, 1, "DOOR", "Door", (100 * cid, 0, 0), back, (100 * cid, 0, 0, 0)),
            world._Record(back, cid, "DOOR", "Door", (0, 0, 0), door, (0, 0, 0, 0)),
            world._Record(cid, cid, "CELL", cells[cid].name, (0, 0, 0)),
        ])
    atlas = world.World(cells, {75: "Town"}, records, providers={})
    day = SimpleNamespace(world=atlas, cur={"cell_id": "00000001", "pos": [0, 0, 0], "game_hour": 12.0},
                          progress=SimpleNamespace(access_warnings={}))
    names_day = {r["name"] for r in town_exploration.interiors(day, set(), limit=3)}
    assert {"Castle Chorrol Great Hall", "Chapel of Dibella", "Arena Bloodworks"} == names_day
    night = SimpleNamespace(world=atlas, cur={"cell_id": "00000001", "pos": [0, 0, 0], "game_hour": 23.0},
                            progress=SimpleNamespace(access_warnings={}))
    assert town_exploration.interiors(night, set(), limit=3) == []


def test_sought_takers_skips_already_donated_duplicate_oddity(monkeypatch):
    museum, eye, amber = 0x4340C, 0x43430, 0x78977
    names = {eye: "Blind Watcher's Eye", amber: "Sheogorath-shaped Amber"}
    reply = dialogue_gates.Reply
    s = _base_session(
        dialogue_gates=dialogue_gates.Gates(replies={
            f"[offer {n.casefold()}]": (
                reply("una armina", at=((museum, 3, 10.0),), items=((fid, 2, 0.0),), quest=museum),
            ) for fid, n in names.items()
        }),
        cur={"possessions": {"items_complete": True, "items": [
            {"id": P.fmt_id(eye), "count": 1},  # duplicate 2nd copy already in pack!
            {"id": P.fmt_id(amber), "count": 1},
        ]}},
        name_of=lambda ref, base: names.get(P.parse_hex_id(base)),
        world=SimpleNamespace(named_in=lambda text: [text]),
        progress=SimpleNamespace(curiosity=SimpleNamespace(
            _answers={("7", "[Offer Blind Watcher's Eye]"): 1},
        )),
    )
    monkeypatch.setattr(sought.quest_log, "stages_now", lambda session: {museum: 10})
    monkeypatch.setattr(sought.quest_spots, "open_stages", lambda session: [
        (museum, "The Museum of Oddities", 10),
    ])
    said = sought.takers(s, "The Museum of Oddities")
    assert "Blind Watcher's Eye" not in said
    assert "Sheogorath-shaped Amber" in said


def test_tracker_quest_score_prevents_false_parking_and_balances_leads():
    s = _base_session(
        saved_journal=quest_log.SavedJournal(((0x100, 10, 0),), 0x100),
        quest_items={"0000ABCD"},
        quest_spots={0x100: (quest_spots.Spot("00000010", (0, 0, 0), 0x2000, 100.0, 20, ((">=", 10),)),)},
    )
    base_score = tracker._quest_score(s, s.cur, s.saved_journal.entries)
    s.quest_updates.pending.add("dungeon quest")
    s.quest_updates.moves += 1
    assert tracker._quest_score(s, s.cur, s.saved_journal.entries) > base_score
    score_after_updates = tracker._quest_score(s, s.cur, s.saved_journal.entries)
    # Entering a quest cell advances score once.
    obs_cell = {**s.cur, "cell_id": "00002000"}
    assert tracker._quest_score(s, obs_cell, s.saved_journal.entries) == score_after_updates + 1
    assert tracker._quest_score(s, obs_cell, s.saved_journal.entries) == score_after_updates + 1
    # Acquiring a quest item advances score once.
    obs_item = {**obs_cell, "possessions": {"items": [{"id": "0000ABCD", "ft": 27, "count": 1}]}}
    assert tracker._quest_score(s, obs_item, s.saved_journal.entries) == score_after_updates + 2
    assert tracker._quest_score(s, obs_item, s.saved_journal.entries) == score_after_updates + 2

    # Balanced round-robin prevents one guild from crowding out others.
    leads = [
        {"title": f"MG {i}", "line": "Mages Guild"} for i in range(5)
    ] + [
        {"title": "Azura", "line": "Daedric"},
        {"title": "The Arena", "line": "Arena"},
        {"title": "A Knife in the Dark", "line": "Dark Brotherhood"},
    ]
    picked = tracker._balanced_leads(leads, limit=4)
    assert [c["line"] for c in picked] == ["Mages Guild", "Daedric", "Arena", "Dark Brotherhood"]


def test_quest_spots_cap_backoff_reset_on_scene_progression_and_honor_watch_scene():
    paranoia = int(next(e for e in quest_guide.entries() if e["title"] == "The Lady of Paranoia")["form"], 16)
    pos = (0.0, 0.0, 0.0)
    s = _base_session(
        quest_catalog={paranoia: quest_log.Quest("The Lady of Paranoia", ())},
        quest_spots={paranoia: (
            quest_spots.Spot("0003567E", pos, 0x100, 300.0, 0, (("==", 130),), aim=True),
        )},
        saved_journal=quest_log.SavedJournal(((paranoia, 130, 0),), paranoia),
        world=SimpleNamespace(
            same_space=lambda a, b: a == b,
            location_label=lambda c, p: "Torture Chamber",
            spots=lambda rows, c, p: [{"name": r[1], "ref": r[2], "cell": P.fmt_id(r[3]), "pos": list(r[4])}
                                      for r in rows],
        ),
        cur={"cell_id": "00000100", "pos": [0.0, 0.0, 0.0], "mode": 1, "nearby": []},
        _stash={"hours": 10.0, "quest_calls": {
            "The Lady of Paranoia": {"stage": 130, "times": 6, "at": 10.0, "here": True,
                                     "moves": 0, "scene_cell": "00000100"},
        }},
    )
    # Stage 130 is a watch scene: stay/listen, do NOT park at 6 visits.
    assert quest_spots.watch_scene(s, "The Lady of Paranoia") is not None
    assert quest_spots.silent(s, "The Lady of Paranoia") is None
    assert "Stay in this room" in quest_spots.aim(s, "The Lady of Paranoia")
    # A quest found broken waits longer than a silent one, and no longer than BROKEN_LONGEST (AI-1063).
    s._stash["quest_calls"]["The Lady of Paranoia"].update(times=30, broken=True)
    assert f"in {quest_spots.BROKEN_LONGEST:.0f} hours" in quest_spots.silent(s, "The Lady of Paranoia")
    # That other quests move on changes nothing. Its own progress does.
    s.quest_updates.moves = 2
    quest_spots._call(s, s.cur)
    assert s._stash["quest_calls"]["The Lady of Paranoia"]["times"] == 30
    quest_spots.reset_calls(s, "The Lady of Paranoia")
    assert s._stash["quest_calls"]["The Lady of Paranoia"]["times"] == 0
    assert quest_spots.silent(s, "The Lady of Paranoia") is None
