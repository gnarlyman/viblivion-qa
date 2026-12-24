"""AI-383: a person is where the last save has them, not where they stand when the game begins."""

import struct
from types import SimpleNamespace

from vibqa.compare.ess_diff import ChangeRecord
from vibqa.play import onward, vision, whereabouts, world

HERO, LATE, GONE, UNSEEN, FALLEN, BROTHER = 0x30, 0x31, 0x32, 0x33, 0x34, 0x35


def _atlas():
    cells = {1: world._Cell("Camp", 60, (0, 0)), 2: world._Cell("Chapel", None, None),
             3: world._Cell("", 60, (3, 0))}

    def person(ref, name, cell=1, kind="NPC_"):
        return world._Record(ref, cell, kind, name, (10.0, 0.0, 5.0))

    return world.World(cells, {60: ""}, [
        person(HERO, "Savlian Matius"), person(GONE, "Valen Dreth"),
        person(LATE, "Antus Odiil", kind="ABSENT"), person(UNSEEN, "Rallus Odiil", kind="ABSENT"),
        person(FALLEN, "Captain Renault"),
        person(BROTHER, "Brother Martin", cell=2),
        world._Record(0x40, 1, "DOOR", "Savlian Matius's Tent", (20.0, 0.0, 5.0)),
    ])


PLACES = {
    HERO: whereabouts.Place(2, (7.0, 8.0, 9.0), None, False),
    LATE: whereabouts.Place(60, (3 * 4096 + 5.0, 40.0, 0.0), 0x409, False),
    GONE: whereabouts.Place(2, (0.0, 0.0, 0.0), 0xC09, False),
    UNSEEN: whereabouts.Place(2, (0.0, 0.0, 0.0), None, False),  # in the save, and nothing says she is on
    FALLEN: whereabouts.Place(2, (1.0, 1.0, 1.0), None, True),
    BROTHER: whereabouts.Place(0x04000EC8, (1.0, 1.0, 1.0), None, False),  # a place of another plugin
}


def _names(hits):
    return [(h["name"], h["cell"], h["pos"]) for h in hits]


def test_the_save_tells_where_people_are() -> None:
    atlas, here = _atlas(), ("1", [0, 0, 0])
    old = atlas.search("Savlian Matius", *here)
    assert old[0]["cell"] == "00000001" and "at_save" not in old[0]
    hits = atlas.search("Savlian Matius", *here, where=PLACES.get)
    assert hits[0]["cell_name"] == "Chapel" and hits[0]["pos"] == [7.0, 8.0, 9.0] and hits[0]["at_save"]
    assert hits[1]["type"] == "DOOR" and "at_save" not in hits[1]
    # Brought on by a quest: never in the search without the save, and none for whom it says nothing.
    assert atlas.search("Odiil", *here) == []
    assert _names(atlas.search("Odiil", *here, where=PLACES.get)) == [
        ("Antus Odiil", "00000003", [3 * 4096 + 5.0, 40.0, 0.0])]
    assert atlas.search("Valen Dreth", *here) and not atlas.search("Valen Dreth", *here, where=PLACES.get)
    assert atlas.search("Captain Renault", *here, where=PLACES.get)[0]["dead"] is True
    martin = atlas.search("Brother Martin", *here, where=PLACES.get)[0]
    assert martin["cell_name"] == "Chapel" and "at_save" not in martin


def test_the_news_says_how_old_it_is_and_puts_people_on_the_ground(monkeypatch) -> None:
    grid = SimpleNamespace(near=lambda x, y, r: [(90.0, 0), (40.0, 1)], pts=[(0, 0, 900.0), (0, 0, 77.0)])
    s = SimpleNamespace(
        world=_atlas(), _stash={"hours": 4.0},
        nav=SimpleNamespace(for_world=lambda w: grid if w == 60 else None),
        cur=dict(cell_id="1", pos=[0, 0, 0], rot=[0, 0, 0], nearby=[], nearby_ok=True, cflags=0),
        name_of=lambda *_: None, survey_query="Odiil")
    monkeypatch.setattr(whereabouts, "read", lambda path: PLACES.get)
    assert vision.survey(s, "Odiil") == []  # no save yet
    whereabouts.saved(s, "save.ess")
    s._stash["hours"] = 9.0
    row = vision.compact(vision.survey(s, "Odiil"))[0]
    assert row["pos"][2] == 77 and row["seen"] == "here at the last save, 5 game hours ago"
    row = vision.compact(vision.survey(s, "Captain Renault"))[0]
    assert row["dead"] and row["seen"].startswith("dead here") and row["cell_name"] == "Chapel"


def test_a_newer_save_with_the_same_person_elsewhere_is_no_other_person() -> None:
    to = {"ref": None, "name": "Vilena Donton", "cell": "00000001"}
    hit = {"name": "Vilena Donton", "cell": "00000002"}
    assert not onward._same(hit, to, "3") and onward._same({**hit, "at_save": True}, to, "3")


def test_a_person_outdoors_far_away_is_placed_by_the_note_of_the_world(monkeypatch) -> None:
    def record(flags, data):
        return ChangeRecord(HERO, 50, flags, 0, len(data), data)

    save = SimpleNamespace(form_ids=(0, 0x1234), header_version=125)
    parsed = {"extras": ((79, 0), (0x11, 60)), "form_flags": 0x409, "actor_tail": {"life_state": 2}}
    monkeypatch.setattr(whereabouts.ess_diff, "_parse_world_actor_or_refr", lambda rec, ess: parsed)
    spot = struct.pack("<I3f", 0, 1.0, 2.0, 0.0)
    place = whereabouts._place(save, record(0x4, spot))
    assert place == (60, (1.0, 2.0, 0.0), 0x409, True) and place.brought_on and not place.gone
    inside = whereabouts._place(save, record(0x80000004, bytes(16) + struct.pack("<I3f", 1, 1.0, 2.0, 3.0)))
    assert inside.cell == 0x1234 and inside.pos == (1.0, 2.0, 3.0)
    assert whereabouts._place(save, record(0x4, spot[:5])) is None  # cut short
    assert whereabouts._place(save, record(0x40, spot)) is None  # never moved
    assert whereabouts.read(None) is None
