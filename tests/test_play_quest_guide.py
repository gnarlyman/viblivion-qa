"""One walkthrough entry per quest: it matches the game, stays short and says nothing unrelated (AI-585)."""

from __future__ import annotations

import json
import math
import re
import struct
from functools import cache
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.test_play_new_game import _session, fresh_launch  # noqa: F401
from vibqa.play import esm_names, quest_guide, quest_spots, skills
from vibqa.play import session as S
from vibqa.play.drivers import MockDriver

MASTER = Path("C:/Program Files (x86)/Steam/steamapps/common/Oblivion/Data/Oblivion.esm")
KNIGHTS = MASTER.with_name("Knights.esp")
FILES = [path for path in (MASTER, KNIGHTS) if path.is_file()]
needs_master = pytest.mark.skipif(not MASTER.is_file(), reason="Oblivion.esm is not installed")
_NAMED = {b"NPC_", b"CREA", b"CELL", b"WRLD", b"REFR", b"DOOR", b"ACTI", b"CONT", b"MISC", b"WEAP", b"ARMO",
          b"CLOT", b"BOOK", b"KEYM", b"ALCH", b"INGR", b"FURN", b"FLOR", b"SGST", b"SLGM", b"AMMO", b"APPA",
          b"LIGH", b"SPEL", b"FACT"}


def records(data: memoryview, wanted=frozenset(_NAMED | {b"QUST"})):
    """Every such record, those inside cells too (`group_records` reads the top groups only)."""
    off, head = 0, esm_names._REC.size
    while off + head <= len(data):
        kind, size, flags, form = esm_names._REC.unpack_from(data, off)
        if kind == b"GRUP":
            off += head
            continue
        if kind in wanted and not flags & 0x20:
            yield kind, form, esm_names._record_data(data, off + head, size, flags)
        off += head + size


@cache
def master() -> tuple[set[str], dict[int, tuple[str, set[int]]]]:
    """(every name in the game, {quest form: (title, stages)})."""
    names, stages = set(), {}
    for kind, form, record in (row for path in FILES for row in records(memoryview(path.read_bytes()))):
        title, found = "", set()
        for sub, raw in esm_names._subrecords(record):
            if sub == b"FULL" and not title:
                title = esm_names._zstr(raw)
            elif sub == b"INDX":
                found.add(struct.unpack("<h", raw[:2])[0])
        if kind == b"QUST":
            stages[form] = (title, found)
        else:
            names.add(title)
    return names, stages


def session(entry: dict, stage: int | None = None) -> SimpleNamespace:
    form = int(entry["form"], 16)
    return SimpleNamespace(
        quest_catalog=None, saved_journal=None,
        live_stages={form: stage} if stage is not None else {})


@pytest.fixture(autouse=True)
def standing(monkeypatch):
    monkeypatch.setattr(quest_guide.quest_log, "stages_now", lambda s: s.live_stages)
    monkeypatch.setattr(quest_guide.quest_log, "stages", lambda saved: {})
    monkeypatch.setattr(quest_guide.quest_log, "over", lambda s: set())
    monkeypatch.setattr(quest_guide.quest_log, "current", lambda s: {})


def checked() -> list[dict]:
    """The entries of the files that are installed."""
    return [e for e in quest_guide.entries() if int(e["form"], 16) >> 24 < len(FILES)]


def entry_of(title: str) -> dict:
    return next(e for e in quest_guide.entries() if e["title"] == title)


def test_entries_are_whole_and_unique():
    found = quest_guide.entries()
    assert len({e["form"] for e in found}) == len(found)
    for entry in found:
        assert entry["title"] and entry["start"] and entry["steps"], entry["title"]
        for step in entry["steps"]:
            assert step["do"] and step["at"][0] <= step["at"][-1], entry["title"]


def test_every_answer_is_short_at_every_stage():
    for entry in quest_guide.entries():
        for stage in (None, *(at for step in entry["steps"] for at in step["at"])):
            status = "not begun" if stage is None else "open"
            answer = quest_guide.told(entry, status, stage)
            assert quest_guide._size(answer) <= quest_guide.LIMIT, (entry["title"], stage)
            body = answer["walkthrough_entry"]
            assert body.get("now") or body.get("start"), (entry["title"], stage)


def test_answer_starts_from_the_current_stage():
    entry = entry_of("Baiting the Trap")
    body = quest_guide.consult(session(entry, 20), "Baiting the Trap")["walkthrough_entry"]
    assert "walk between the two inactive switches" in body["now"][0]
    assert not any("Kiliban" in row and "first room" in row for row in body.get("then", ()))
    body = quest_guide.consult(session(entry), "how do I do baiting the trap?")["walkthrough_entry"]
    assert body["at"] == "not begun" and body["start"] == entry["start"]


def test_what_comes_later_is_told_as_later_and_nobody_lies_in_wait_for_it():
    """Urzara read the whole entry at stage 40, went to the alley of stage 60 and listened there."""
    entry, wait = entry_of("The Lady of Paranoia"), {"type": "listen", "unseen": True}
    body = quest_guide.consult(session(entry, 40), "The Lady of Paranoia")["walkthrough_entry"]
    assert "before `now` is done" in body["order"] and any("alley" in row for row in body["then"])
    assert "Anya Herrick" in quest_guide.too_soon(session(entry, 40), wait, entry["title"])
    assert quest_guide.too_soon(session(entry, 60), wait, entry["title"]) is None
    assert quest_guide.too_soon(session(entry, 40), {"type": "listen"}, entry["title"]) is None
    assert quest_guide.too_soon(session(entry, 40), wait, "Nocturnal") is None  # planned for another quest
    last = quest_guide.told(entry, "open", 130)["walkthrough_entry"]
    assert "order" not in last and "then" not in last


def test_a_step_without_another_way_is_said_to_be_one():
    title = "The Lady of Paranoia"
    assert "There is no other way" in quest_guide.brief(session(entry_of(title), 40), title)[title]
    assert "Anya Herrick says" not in quest_guide.brief(session(entry_of(title), 50), title)[title]
    # batch1_good_180 spared Ma'zaddha six times, and then left the quest alone.
    for stage, there in ((45, False), (50, True), (55, True), (60, False)):
        told = quest_guide.brief(session(entry_of(title), stage), title)[title]
        assert ("First Ma'zaddha" in told) is there
    # They told Syl, went out for a look at Muurine's house, and the execution never came about (G-214).
    for stage in (120, 130):
        assert "House of Dementia" in quest_guide.brief(session(entry_of(title), stage), title)[title]


@pytest.mark.parametrize("query", ["Cheydinhal Recommendation", "cheydinhal recomendation",
                                   "where is the Cheydinhal recommendation quest"])
def test_a_title_is_found_in_other_words(query):
    assert [e["title"] for e in quest_guide.titled(query)] == ["Cheydinhal Recommendation"]


@pytest.mark.parametrize("query", ["Zzzzzz", "gold", "Opportunities", "quest", "the"])
def test_nothing_is_said_about_something_else(query):
    assert quest_guide.consult(session(quest_guide.entries()[0]), query) is None


def test_a_place_lists_the_quests_that_name_it():
    answer = quest_guide.consult(session(quest_guide.entries()[0]), "Cheydinhal")
    titles = [row["quest"] for row in answer["quests_naming_it"]]
    assert "Cheydinhal Recommendation" in titles
    assert quest_guide._size(answer) <= quest_guide.LIMIT


def test_who_is_named_in_one_quest_gets_its_whole_entry():
    body = quest_guide.consult(session(entry_of("Paranoia")), "Glarthir")["walkthrough_entry"]
    assert body["quest"] == "Paranoia" and "midnight" in body["start"] and body["then"]


def test_of_quests_with_one_name_the_begun_one_is_told():
    same = [entry for entry in quest_guide.entries() if entry["title"] == "Blood Price"]
    assert len(same) == 10
    asked = quest_guide.consult(session(same[3]), "Blood Price")["quests_naming_it"]
    assert len({row["hint"] for row in asked}) == len(asked) > 5
    stage = same[3]["steps"][0]["at"][0]
    body = quest_guide.consult(session(same[3], stage), "blood price")["walkthrough_entry"]
    assert body["at"] == f"stage {stage}" and body["now"][0].endswith(same[3]["steps"][0]["do"])


@pytest.mark.parametrize("done, now, gone", [
    ({20}, [], []),  # the count has just told of them: they come next
    ({20, 45, 110, 130}, ["Done: Hloval. Still to do: Desideratus", "Althel's Arrows"], ["Give Hloval"]),
    ({20, 45, 60, 130}, ["Done: Desideratus, Hloval. Still to do: Get Althel's Arrows"], ["Annius left"]),
    ({20, 45, 60, 95, 130, 140}, ["Ask Count Cirion for help"], ["Get Althel's", "Give Hloval"]),
])
def test_parts_in_any_order_are_to_do_until_each_is_done(monkeypatch, done, now, gone):
    # batch1_neutral_165: Hloval was helped first. The guide sent it back to him, and never to the other two.
    entry, stage = entry_of("Ghosts of Vitharn"), max(done)
    monkeypatch.setattr(quest_guide.quest_log, "progress_now", lambda s: {0x120DA: (frozenset(done), {})})
    s = session(entry, stage)
    for body in (quest_guide.consult(s, "Ghosts of Vitharn")["walkthrough_entry"]["now"],
                 [quest_guide.brief(s)["Ghosts of Vitharn"]]):
        text = " ".join(body)
        assert all(part in text for part in now) and not any(part in text for part in gone)
        assert now or "Hear Count Cirion" in text
    monkeypatch.setattr(quest_guide.quest_log, "progress_now", lambda s: {})
    assert quest_guide.consult(s, "Ghosts of Vitharn")["walkthrough_entry"]["now"]  # nothing known: as before


@pytest.mark.parametrize("done, now, gone", [
    ({30, 40}, ["Done: the corpses are found. Still to do: Kill every troll"], ["Tell Drarana", "Find the"]),
    ({30, 35}, ["Done: every troll is dead. Still to do: Find the"], ["Tell Drarana", "Kill every"]),
    ({30, 35, 40}, ["Tell Drarana Thelis"], ["Kill every", "Find the"]),
])
def test_when_all_parts_are_over_only_what_comes_after_them_is_left(monkeypatch, done, now, gone):
    # batch1_knight_195 went back into Swampy Cave 18 times after the last troll was dead.
    entry = entry_of("Mystery at Harlun's Watch")
    monkeypatch.setattr(quest_guide.quest_log, "progress_now", lambda s: {0x3571B: (frozenset(done), {})})
    text = quest_guide.brief(session(entry, max(done)))["Mystery at Harlun's Watch"]
    assert all(part in text for part in now) and not any(part in text for part in gone)


@pytest.mark.parametrize("done, wants", [
    ({20}, False), ({20, 80, 130}, True), ({20, 95, 130}, False)])
def test_an_open_step_that_only_an_unseen_hand_can_do_is_known(monkeypatch, done, wants):
    # batch1_good_188 stood at stage 130 with Althel still waiting for her arrows.
    monkeypatch.setattr(quest_guide.quest_log, "progress_now", lambda s: {0x120DA: (frozenset(done), {})})
    s = session(entry_of("Ghosts of Vitharn"), max(done))
    assert quest_guide.wants_unseen(s) is wants


def test_what_is_only_to_be_had_unseen_is_marked():
    assert quest_guide.unseen("00012D23") and not quest_guide.unseen("00053025")
    assert not quest_guide.unseen(None)


def test_a_passage_must_speak_of_what_was_asked():
    passage = {"instruction": "Opportunities. Advancement in the guild opens new work."}
    assert not quest_guide.relates("Manual of Spellcraft", passage)
    assert quest_guide.relates("Opportunities", passage)


@pytest.mark.parametrize(("gone", "stage", "lost"), [
    ({"Marz"}, None, None),
    ({"Marz", "Ohtesse"}, None, "Marz and Ohtesse are"),
    ({"Marz", "Ohtesse"}, 10, None),  # begun: they are needed no more
    ({"Oleta"}, None, "Oleta is"), ({"Oleta"}, 10, "Oleta is")])
def test_a_quest_whose_people_are_gone_is_told_as_lost(monkeypatch, gone, stage, lost):
    entry = entry_of("Restoration Training")
    s = session(entry, stage)
    monkeypatch.setattr(quest_guide.whereabouts, "not_in_world", lambda _, name: name in gone)
    body = quest_guide.consult(s, "Restoration Training")["walkthrough_entry"]
    text = body["start"] if stage is None else body["now"][0]
    assert text.startswith(f"Lost: {lost}") if lost else not text.startswith("Lost")
    assert not lost or "then" not in body
    assert bool(quest_guide.beyond(s, entry)) == bool(lost)


def test_who_is_needed_is_named_among_the_people():
    rows = [e for e in quest_guide.entries() if e.get("begun_by") or e.get("lost_without")]
    assert len(rows) == 21
    assert all({*e.get("begun_by", ()), *e.get("lost_without", ())} <= {*e["people"]} for e in rows)


@needs_master
def test_titles_forms_and_stages_are_the_games():
    _, quests = master()
    wrong = []
    for entry in checked():
        title, stages = quests.get(int(entry["form"], 16), ("", set()))
        if title != entry["title"]:
            wrong.append((entry["title"], "title", title))
        rows = [*entry["steps"], *(w for w in entry["watch"] if not isinstance(w, str))]
        wrong += [(entry["title"], at) for row in rows for at in row["at"] if at not in stages]
    assert not wrong, json.dumps(wrong)


@needs_master
def test_names_are_the_games():
    names, _ = master()
    wrong = [(e["title"], n) for e in checked() for n in quest_guide._names(e) if n not in names]
    assert not wrong, json.dumps(wrong)


@needs_master
def test_every_quest_has_an_entry():
    rows = quest_guide.coverage(MASTER, FILES[1:])
    assert len(FILES) == 1 or rows["Knights of the Nine"]["have"] == 11
    assert not {line: row["missing"] for line, row in rows.items() if row["missing"]}


@needs_master
def test_the_words_are_our_own():
    """No run of eight words of the journal, of what people say or of a book: the repo is public."""
    size, theirs = 8, set()

    def runs(text):
        words = re.findall(r"[a-z']+", text.casefold())
        return (tuple(words[i:i + size]) for i in range(len(words) - size + 1))

    def texts(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, (list, dict)):
            for row in value.values() if isinstance(value, dict) else value:
                yield from texts(row)

    for _, _, record in (row for path in FILES for row in records(
            memoryview(path.read_bytes()), {b"QUST", b"INFO", b"BOOK"})):
        for sub, raw in esm_names._subrecords(record):
            if sub in (b"CNAM", b"NAM1", b"DESC"):
                theirs.update(runs(bytes(raw).decode("latin1")))
    assert len(theirs) > 100_000
    assert not [text for text in texts(list(quest_guide.entries())) if theirs.intersection(runs(text))]


def test_the_guide_consult_answers_with_the_entry(fresh_launch):  # noqa: F811
    s = _session(fresh_launch, MockDriver("fixed_list", fixed_list=[]))
    s._senses = lambda *a: {"mode": "game"}
    s.guide = S.Walkthrough(S.load_plan(Path(S.__file__).parent / "walkthroughs/field_training.txt"))
    s.guide.reference, s.live_stages = True, {}
    said = s._skill_for(dict(type="consult", topic="guide", query="Baiting the Trap"))()
    assert said["walkthrough_entry"]["quest"] == "Baiting the Trap" and "passage" not in said
    said = s._skill_for(dict(type="consult", topic="guide", query="Zzzzzz"))()
    assert "walkthrough_entry" not in said


def test_the_planner_is_told_what_each_open_quest_wants_now(monkeypatch):
    """Mazgra left Erthor in the cave and went to report, twice. The guide says why Erthor stays (AI-587)."""
    rescue, other = entry_of("Skingrad Recommendation"), entry_of("Baiting the Trap")
    s = session(rescue, 17)
    s.live_stages[int(other["form"], 16)] = 20
    told = quest_guide.brief(s, "ask Erthor for the skingrad recommendation")
    assert list(told) == ["Skingrad Recommendation", "Baiting the Trap"]
    assert "kill the zombies" in told["Skingrad Recommendation"] and "offers to follow" in told[
        "Skingrad Recommendation"]
    assert len(told["Baiting the Trap"]) <= 260
    assert len(quest_guide.brief(s, "", 400)) == 1  # no room for both
    monkeypatch.setattr(quest_guide.quest_log, "over", lambda s: set(s.live_stages))
    assert quest_guide.brief(s) == {}


def test_what_is_done_of_a_step_with_several_parts_is_said_first():
    """The Countess of Chorrol had promised her soldiers. After a talk with the next count rt_shara_16 went to
    ask the Countess for them (AI-602)."""
    entry = entry_of("Allies for Bruma")
    form, s = int(entry["form"], 16), session(entry, 42)
    promised = "I spoke to the Countess of Chorrol. She promised to send some of her best soldiers."
    s.quest_catalog = {form: SimpleNamespace(title=entry["title"], entries=(
        (10, "Jauffre is worried."), (25, promised), (42, "I closed the gate outside of Chorrol.")))}
    s.saved_journal = SimpleNamespace(entries=(
        (form, 25, 1), (form, 42, 2), (form, 10, 0), (form + 1, 25, 1)))
    now = quest_guide.brief(s)["Allies for Bruma"]
    assert now.startswith(f"Done of it: {promised} / I closed the gate") and "Ask each ruler" in now
    assert "worried" not in now
    s.saved_journal = SimpleNamespace(entries=((form, 10, 0),))
    assert "Done of it" not in quest_guide.brief(s)["Allies for Bruma"]


def test_a_choice_is_told_before_she_is_in_it():
    """rt_life_09 read about refusing Harrow when Harrow already had her sword and armor (AI-597)."""
    entry = entry_of("Dagon Shrine")
    now = quest_guide.brief(session(entry, 30), "Dagon Shrine")["Dagon Shrine"]
    assert "You choose next." in now and "refuse Harrow" in now and "robe" in now
    assert "You choose next." not in quest_guide.brief(session(entry, 40), "Dagon Shrine")["Dagon Shrine"]
    assert "Living Quarters" in quest_guide.brief(session(entry, 50), "Dagon Shrine")["Dagon Shrine"]
    vile = quest_guide.brief(session(entry_of("Clavicus Vile"), 40), "Clavicus Vile")["Clavicus Vile"]
    assert "take: " in vile and " Or: spare: " in vile  # a bare "take" says nothing


def test_what_a_quest_asks_for_and_she_carries_is_said():
    """rt_life_12 looked for three other offerings with the Bonemeal in her pack (AI-610)."""
    entry = entry_of("Meridia")
    s, names = session(entry), {"00000001": "Bonemeal", "00000002": "Steel Cuirass", "0000000F": "Gold"}
    s.magic, s.name_of = None, lambda ref, fid: names.get(fid)
    s.cur = {"possessions": {"items": [{"id": f, "ft": 25, "count": 3} for f in names]}}
    assert quest_guide.consult(s, "Meridia")["in_your_pack"] == {"Bonemeal": 3}
    s.live_stages = {int(entry["form"], 16): min(quest_guide._span(x)[0] for x in entry["steps"])}
    assert quest_guide.brief(s)["Meridia"].endswith("In your pack: Bonemeal.")
    s.cur = {}
    assert "in_your_pack" not in quest_guide.consult(s, "Meridia")
    assert "In your pack" not in quest_guide.brief(s)["Meridia"]


def test_where_the_ways_part(monkeypatch):
    """AI-831: "Follow Me" sets stage 75, and the way with the letter begins at 70."""
    ms10 = 0x17838
    for stage in (60, 70, 74):
        ways = quest_guide.parting(ms10, stage, 75)
        assert len(ways) == 2 and ways[0].startswith("lawful:") and ways[1].startswith("Llevana's way:")
    assert not quest_guide.parting(ms10, 60, 70)  # Garrus brings her to the fork and no further
    assert not quest_guide.parting(ms10, 80, 95)  # Ulrich is dead, and only the report is left
    assert not quest_guide.parting(ms10, 90, 95)  # the letter goes to Garrus
    assert not quest_guide.parting(0x5, 10, 20)


def test_a_step_can_name_the_spot_to_stand_at():
    paranoia = int(entry_of("The Lady of Paranoia")["form"], 16)
    (ref, cell, pos), = quest_guide.spots(paranoia, 60)
    assert (ref, cell, len(pos)) == ("0002065D", 0x122F0, 3)
    assert not quest_guide.spots(paranoia, 55) and not quest_guide.spots(paranoia, 70)
    s = SimpleNamespace(quest_catalog={paranoia: SimpleNamespace(title="The Lady of Paranoia")},
                        completed_quests=(), quest_spots={},
                        cur={"active_quest": f"0x{paranoia:08X}", "active_quest_stage": 65})
    assert [(title, spot.pos) for title, spot in quest_spots.aiming(s)] == [("The Lady of Paranoia", pos)]
    assert not quest_spots.waiting(s)  # it says where to stand, not that being there is enough


def _stakeout(yaw):
    """At the place of "A Rat Problem", with Quill-Weave 500 units to the west and somebody else nearer."""
    rats = int(entry_of("A Rat Problem")["form"], 16)
    (_, cell, pos), = quest_guide.spots(rats, 70)
    names = {"0000BC69": "Quill-Weave", "0000A2A1": "Heinrich Oaken-Hull"}
    return SimpleNamespace(
        quest_catalog={rats: SimpleNamespace(title="A Rat Problem")}, completed_quests=(), quest_spots={},
        world=SimpleNamespace(same_space=lambda a, b: a == b, worldspace=lambda cell: None), seq=1,
        name_of=lambda ref, base: names.get(ref), guide=None,
        cur={"active_quest": f"0x{rats:08X}", "active_quest_stage": 70, "cell_id": f"{cell:08X}",
             "rot": [0.0, 0.0], "pos": list(pos), "mode": 1, "body": {"sneaking": 1}, "nearby": [
                 {"ref": "0x0000A2A1", "ft": 35, "pos": [pos[0] + 50, pos[1], pos[2]]},
                 {"ref": "0x0000BC69", "ft": 35, "pos": [pos[0] - 500, pos[1], pos[2]], "yaw": yaw}]})


def test_who_is_lain_in_wait_for_is_kept_in_sight():
    """The rats' feeder is caught only when the player looks at them. Brienne listened at a door far from
    where the meat is laid, and nobody turned her head (vanilla_new_good_007)."""
    s = _stakeout(0.0)
    pos = s.cur["pos"]
    assert math.dist(pos, (-192834, -28288, 383)) < 700  # where the meat is laid; the script allows 2000
    assert quest_spots.watched(s, s.cur)["ref"] == "0000BC69"  # not whoever happens to be nearer
    turn = [line.split() for line in skills._eyes_on(s, s.cur)]
    assert sum(int(k[2]) for k in turn if k[1] == "mouse_move") < 0  # to the left, where Quill-Weave is
    assert quest_spots.watched(s, {**s.cur, "pos": [pos[0] + 2000, *pos[1:]]}) is None


@pytest.mark.parametrize("yaw, seen", [(math.pi / 2, True), (-math.pi / 2, False)])
def test_she_watches_from_behind_their_back(monkeypatch, yaw, seen):
    """Quill-Weave does it only while they do not see the player, and stood face to face with her for three
    hours of the game (lab_carry53)."""
    s = _stakeout(yaw)
    x, y, z = s.cur["nearby"][1]["pos"]
    pts = [(x + 300, y, z), (x - 300, y, z), (x - 600, y, z), (x - 100, y, z)]
    s.nav = SimpleNamespace(pts=pts, near=lambda a, b, reach: sorted(
        (math.dist(p[:2], (a, b)), i) for i, p in enumerate(pts) if math.dist(p[:2], (a, b)) <= reach))
    walks = []

    def walk(session, spot):
        walks.append(spot)
        session.cur = {**session.cur, "pos": list(spot)}

    monkeypatch.setattr(skills, "nav_for", lambda session, obs: session.nav)
    monkeypatch.setattr(skills, "_travel", walk)
    s.step = lambda turn, kind: {**s.cur, "frames_run": turn.frames}
    assert skills.overhear(s)["outcome"] == "quiet"
    assert walks == ([[x - 300, y, z]] if seen else [])  # not right behind them, and not further than needed


def test_plugin_form_resolution_packed_shield_and_watch_scene():
    from vibqa.play import alignment

    umaril = entry_of("Umaril the Unfeathered")
    assert umaril["plugin"] == "Knights.esp"
    s = SimpleNamespace(
        plugins=[Path("Oblivion.esm"), *[Path(f"DLC{i}.esp") for i in range(9)], Path("Knights.esp")],
        quest_catalog={0x0A002D37: SimpleNamespace(title="Umaril the Unfeathered")},
    )
    assert quest_guide.resolve_form(s, umaril) == 0x0A002D37

    wisdom = entry_of("Wisdom of the Ages")
    shield_sess = SimpleNamespace(
        cur={"possessions": {"items": [
            {"id": "0x00000100", "ft": 20, "count": 1},
            {"id": "0x00000101", "ft": 27, "count": 1},
        ]}},
        magic=None,
        name_of=lambda ref, fid: {"00000100": "Shield", "00000101": "Rodgar's Book"}.get(fid),
    )
    assert quest_guide.packed(shield_sess, "Then travel Shield of the Crusader.", entry=wisdom) == {}
    assert quest_guide.packed(shield_sess, "Then travel Shield of the Crusader.") == {}
    assert quest_guide.packed(
        shield_sess, "Carry Rodgar's Book to the statue.", entry=wisdom,
    ) == {"Rodgar's Book": 1}

    paranoia = entry_of("The Lady of Paranoia")
    assert quest_guide.watch_scene(int(paranoia["form"], 16), 130) is not None
    assert quest_guide.watch_scene(int(paranoia["form"], 16), 10) is None

    vile = entry_of("Clavicus Vile")
    good_ans = quest_guide.told(vile, "open", 45, align=alignment.parse("lawful_good"))["walkthrough_entry"]
    assert good_ans["recommended_branch"] == "spare"
    assert any("[fits Lawful Good]" in row for row in good_ans["now"])
    evil_ans = quest_guide.told(vile, "open", 45, align=alignment.parse("chaotic_evil"))["walkthrough_entry"]
    assert evil_ans["recommended_branch"] == "take"
    assert any("[fits Chaotic Evil]" in row for row in evil_ans["now"])


@pytest.mark.parametrize("done, now, gone", [
    ({50}, "things in there", "Return to Ranarr-Jo"),
    ({50, 70}, "Done: the notebook. Still to do: Upset", "Return"),
    ({50, 60}, "Done: the house is upset. Still to do: Get the notebook", "Upset"),
    ({50, 60, 70, 80}, "Return to Ranarr-Jo", "Upset")])
def test_the_notebook_alone_is_not_enough_for_ranarr_jo(monkeypatch, done, now, gone):
    """Urzara brought it to him three times, and the guide sent them back: he wants the house upset too."""
    entry = entry_of("Everything In Its Place")
    monkeypatch.setattr(quest_guide.quest_log, "progress_now", lambda s: {
        int(entry["form"], 16): (frozenset(done), {})})
    text = quest_guide.brief(session(entry, max(done)))[entry["title"]]
    assert now in text and gone not in text


def test_the_jail_step_names_the_lock_to_be_caught_at():
    """The chest beside the jailor, and no cell: those lie out of his sight, and Elara opened all five."""
    entry, cell = entry_of("Two Sides of the Coin"), "00051803"
    assert quest_guide.to_be_caught(session(entry, 30), cell)
    assert not any(quest_guide.to_be_caught(session(entry, at), cell) for at in (20, 35, None))
    assert not quest_guide.to_be_caught(session(entry, 30), "000937E8")
    assert not quest_guide.to_be_caught(session(entry, 30), None)


def test_how_to_get_into_the_jail_of_bruma_and_what_to_do_there():
    """Veyra stood before guards and shut doors for 130 decisions, and nobody minds that. Trying the lock of a
    cell before the jailor did it. Asleep before the talk, they would have served the sentence for nothing."""
    entry = entry_of("Two Sides of the Coin")
    now = quest_guide.brief(session(entry, 30))[entry["title"]]
    assert "Auto Attempt" in now and "Go to Jail, not the fine." in now and "bed" not in now
    now = quest_guide.brief(session(entry, 35))[entry["title"]]
    assert now.index("talk to Jorundr") < now.index("sleep") and "Auto Attempt" not in now


@pytest.mark.parametrize("name, stage", [
    ("Andragil", 20), ("Forest Guardian", 21)])
def test_who_only_tests_her_is_borne_while_the_test_is_on(name, stage):
    """Urzara killed Andragil in the test of the shield, and with that the only master of Block."""
    entry = next(e for e in quest_guide.entries() if any(name in s.get("bear", ()) for s in e["steps"]))
    assert quest_guide.to_bear(session(entry, stage), name)
    assert not quest_guide.to_bear(session(entry, stage), "Bandit")
    assert not quest_guide.to_bear(session(entry, stage), None)
    assert not any(quest_guide.to_bear(session(entry, at), name) for at in (100, None))
