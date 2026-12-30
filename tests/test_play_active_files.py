"""The game's data as the active files leave it (AI-959)."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from vibqa.play import advancement, commerce, contents, dialogue_gates, magic, quest_log, quest_targets
from vibqa.play import esm_names as E

MASTER = Path("C:/Program Files (x86)/Steam/steamapps/common/Oblivion/Data/Oblivion.esm")


def _sub(kind, raw):
    return struct.pack("<4sH", kind, len(raw)) + raw


def _rec(kind, fid, *subs, flags=0):
    data = b"".join(_sub(k, v) for k, v in subs)
    return struct.pack("<4sIII4x", kind, len(data), flags, fid) + data


def _group(label, *records, kind=0):
    data = b"".join(records)
    return struct.pack("<4sI4sI4x", b"GRUP", 20 + len(data), label, kind) + data


def _id(form):
    return struct.pack("<I", form)


@pytest.fixture
def files(tmp_path):
    (tmp_path / "Oblivion.esm").write_bytes(
        _rec(b"TES4", 0)
        + _group(b"MISC", _rec(b"MISC", 1, (b"FULL", b"Cup\0")), _rec(b"MISC", 2, (b"FULL", b"Old\0")),
                 _rec(b"MISC", 3, (b"FULL", b"Gone\0"))))
    (tmp_path / "First.esp").write_bytes(
        _rec(b"TES4", 0, (b"MAST", b"Oblivion.esm\0")) + _group(b"MISC", _rec(b"MISC", 0x01000009)))
    # Its own forms are 01 in the file, and 02 in the game, where First.esp comes before it.
    (tmp_path / "Second.esp").write_bytes(
        _rec(b"TES4", 0, (b"MAST", b"Oblivion.esm\0"))
        + _group(b"MISC", _rec(b"MISC", 2, (b"FULL", b"New\0")), _rec(b"MISC", 3, flags=E.DELETED),
                 _rec(b"MISC", 0x01000005, (b"FULL", b"Relic\0"), flags=commerce.QUEST_ITEM))
        + _group(b"ARMO", _rec(b"ARMO", 0x01000006, (b"ENAM", _id(0x01000007)), (b"SCRI", _id(4))))
        + _group(b"CREA", _rec(b"CREA", 0x01000010, (b"ENAM", _id(0x01000007))))
        + _group(b"FLOR", _rec(b"FLOR", 0x01000008, (b"PFIG", _id(0x01000005))))
        + _group(b"SPEL", _rec(b"SPEL", 0x0100000A, (b"SCIT", _id(0x0100000B) + bytes(12))))
        + _group(b"LVLI", _rec(
            b"LVLI", 0x0100000C, (b"LVLO", struct.pack("<h2xIh2x", 1, 0x01000005, 1)),
            (b"LVLO", struct.pack("<hIh", 1, 0x01000006, 1))))
        + _group(b"CONT", _rec(b"CONT", 0x0100000D, (b"CNTO", struct.pack("<Ii", 0x0100000C, 1))))
        + _group(b"CELL", _group(b"\0" * 4, _group(b"\0" * 4, _rec(b"CELL", 0x0100000E), _group(
            _id(0x0100000E), _group(_id(0x0100000E), _rec(
                b"REFR", 0x0100000F, (b"NAME", _id(0x0100000D)), (b"XGLB", _id(0x01000001))),
                kind=9), kind=6), kind=3), kind=2)))
    return tmp_path / "Oblivion.esm", ["First.esp", "Second.esp"]


def _read(files, *kinds, **more):
    paths, _ = E.active(*files)
    return {form: dict(E._subrecords(data)) for _, form, data in E.records(paths, set(kinds), **more)}


def test_a_form_is_what_the_last_file_makes_of_it(files):
    found = _read(files, b"MISC")
    assert {form: subs.get(b"FULL") for form, subs in found.items()} == {
        1: b"Cup\0", 2: b"New\0", 0x01000009: None, 0x02000005: b"Relic\0"}  # 3 is deleted
    assert set(_read(files, b"MISC", flag=commerce.QUEST_ITEM)) == {0x02000005}


def test_without_a_list_only_the_master_counts(files, monkeypatch):
    monkeypatch.setattr(E, "load_order", lambda *_: pytest.fail("looked for what is active on this machine"))
    assert E.active(files[0])[0] == (files[0],)
    assert set(_read((files[0], None), b"MISC")) == {1, 2, 3}


def test_the_ids_inside_are_those_of_the_running_game(files):
    armor = _read(files, b"ARMO")[0x02000006]
    assert armor[b"ENAM"] == _id(0x02000007) and armor[b"SCRI"] == _id(4)
    assert _read(files, b"CREA")[0x02000010][b"ENAM"] == _id(0x01000007)  # another field of that name
    assert _read(files, b"FLOR")[0x02000008][b"PFIG"] == _id(0x02000005)
    assert _read(files, b"SPEL")[0x0200000A][b"SCIT"][:4] == _id(0x0200000B)
    paths, _ = E.active(*files)
    (data,) = (data for _, _, data in E.records(paths, {b"LVLI"}))
    assert [raw for _, raw in E._subrecords(data)] == [
        struct.pack("<h2xIh2x", 1, 0x02000005, 1), struct.pack("<hIh", 1, 0x02000006, 1)]
    assert contents.load(*files)["0200000D"] == {"02000005"}  # through the list


def test_what_stands_in_the_cells_is_read_too(files):
    paths, _ = E.active(*files)
    rows = {ref: (kind, cell, dict(E._subrecords(read())))
            for kind, _, ref, _, cell, read in E.placed(paths, {b"CELL", b"REFR"})}
    assert rows[0x0200000E][0] == b"CELL"
    assert rows[0x0200000F] == (b"REFR", 0x0200000E, {b"NAME": _id(0x0200000D), b"XGLB": _id(0x02000001)})
    assert not list(E.placed(paths, {b"ACHR"}))


def test_a_kind_whose_ids_are_not_translated_is_refused(files):
    with pytest.raises(ValueError, match="STAT"):
        _read(files, b"STAT")


def test_the_condition_of_a_plugins_gear_is_known(tmp_path):
    """The Crusader's relics showed no wear: only the master's gear had a full condition to compare with."""
    def shield(form, name, health):
        return _rec(b"ARMO", form, (b"FULL", name), (b"BMDT", b"\x00\x20\x80\x00"),
                    (b"DATA", struct.pack("<HIIf", 1000, 100, health, 10.0)))

    master, plugin = tmp_path / "Oblivion.esm", tmp_path / "Knights.esp"
    master.write_bytes(_rec(b"TES4", 0) + _group(b"ARMO", shield(1, b"Old Shield\0", 100)))
    plugin.write_bytes(_rec(b"TES4", 0, (b"MAST", b"Oblivion.esm\0")) + _group(
        b"ARMO", shield(1, b"Mended Shield\0", 200), shield(0x01000002, b"Shield of the Crusader\0", 1500)))
    assert advancement.training(master).durability == {"00000001": ("ARMO", "Old Shield", 100, False)}
    known = advancement.training(master, [plugin])
    assert known.durability == {"00000001": ("ARMO", "Mended Shield", 200, False),
                                "01000002": ("ARMO", "Shield of the Crusader", 1500, False)}
    assert known.gear["01000002"] == known.labels["shield of the crusader"] == "Heavy Armor"


def _asks(function, first, second=0, size=24):
    return b"CTDA", struct.pack("<B3xf4I", 0, 1.0, function, first, second, 0)[:size]


def _info(form, *subs, flags=0):
    return _rec(b"INFO", form, *subs, flags=flags)


@pytest.fixture
def spoken(tmp_path):
    """RUMORS (0x10) has three answers. The plugin adds some, changes one, and brings a topic of its own."""
    own = 0x01000000
    (tmp_path / "Oblivion.esm").write_bytes(
        _rec(b"TES4", 0) + _group(
            b"DIAL", _rec(b"DIAL", 0x10, (b"FULL", b"Rumors\0")),
            _group(_id(0x10), *(_info(n, (b"QSTI", _id(q)), (b"NAM1", b"old\0"))
                                for n, q in ((0x21, 1), (0x22, 1), (0x23, 2))), kind=7),
            _rec(b"DIAL", 0x11, (b"FULL", b"Bye\0")), _group(_id(0x11), _info(0x24), kind=7)))
    (tmp_path / "More.esp").write_bytes(
        _rec(b"TES4", 0, (b"MAST", b"Oblivion.esm\0")) + _group(
            b"DIAL", _rec(b"DIAL", 0x10, (b"FULL", b"Rumors\0")),
            _group(_id(0x10), _info(own + 1, (b"QSTI", _id(1)), (b"PNAM", _id(0x21))),
                   _info(own + 2, (b"QSTI", _id(1)), (b"PNAM", _id(own + 1))),
                   _info(own + 3, (b"QSTI", _id(2)), (b"PNAM", _id(0))),
                   _info(own + 4, (b"QSTI", _id(own + 7)), (b"PNAM", _id(0)), _asks(72, own + 8),
                         _asks(214, 0x4D525345), _asks(60, 5, own + 6)),
                   _info(0x22, (b"QSTI", _id(1)), (b"NAM1", b"new\0")), kind=7),
            _rec(b"DIAL", own + 9, (b"FULL", b"The relics\0")), _group(_id(own + 9), _info(own + 5), kind=7)))
    return tmp_path / "Oblivion.esm", ["More.esp"]


def test_a_plugin_adds_its_answers_to_a_topic_and_wipes_none(spoken):
    said, title = {}, {}
    for kind, form, topic, data in E.talk(E.active(*spoken)[0]):
        if kind == b"DIAL":
            title[topic] = dict(E._subrecords(data))[b"FULL"]
        else:
            assert topic in title  # it comes before what is said on it
            said.setdefault(topic, {})[form] = list(E._subrecords(data))
    own = 0x01000000
    # After the answer it names, first of its quest, or last when that quest has none here.
    assert list(said[0x10]) == [0x21, own + 1, own + 2, 0x22, own + 3, 0x23, own + 4]
    assert (b"NAM1", b"new\0") in said[0x10][0x22] and list(said[0x11]) == [0x24]
    assert title[own + 9] == b"The relics\0" and list(said[own + 9]) == [own + 5]
    assert [form for kind, form, *_ in E.talk(E.active(spoken[0])[0]) if kind == b"INFO"] == [
        0x21, 0x22, 0x23, 0x24]


def test_a_condition_names_forms_of_the_running_game(tmp_path):
    (tmp_path / "Oblivion.esm").write_bytes(_rec(b"TES4", 0))
    (tmp_path / "First.esp").write_bytes(_rec(b"TES4", 0, (b"MAST", b"Oblivion.esm\0")))
    own, here = 0x01000005, 0x02000005  # in the file, and in the game
    (tmp_path / "Second.esp").write_bytes(
        _rec(b"TES4", 0, (b"MAST", b"Oblivion.esm\0"))
        + _group(b"PACK", _rec(
            b"PACK", 0x01000001, _asks(72, own), _asks(60, own, own), _asks(214, own), _asks(59, own, own),
            _asks(76, own, size=20), (b"PTDT", struct.pack("<iIi", 0, own, 0)),
            (b"PTDT", struct.pack("<iIi", 2, own, 0))))
        + _group(b"QUST", _rec(b"QUST", 0x01000002, (b"QSTA", _id(own) + bytes(4)), _asks(79, own, 3))))
    files = tmp_path / "Oblivion.esm", ["First.esp", "Second.esp"]
    rows = {form: [raw for _, raw in E._subrecords(data)]
            for _, form, data in E.records(E.active(*files)[0], {b"PACK", b"QUST"})}
    assert rows[0x02000001] == [raw for _, raw in (
        _asks(72, here), _asks(60, here, here), _asks(214, own), _asks(59, here, own),
        _asks(76, here, size=20),
        (b"", struct.pack("<iIi", 0, here, 0)), (b"", struct.pack("<iIi", 2, own, 0)))]
    assert rows[0x02000002] == [_id(here) + bytes(4), _asks(79, here, 3)[1]]


def test_only_what_is_looked_for_is_found_in_the_world(files):
    paths, _ = E.active(*files)
    assert [row[:3] for row in E.standing(paths, {0x0200000D})] == [(0x0200000D, 0x0200000F, 0x0200000E)]
    assert not list(E.standing(paths, {0x0200000C}))


@pytest.mark.skipif(not MASTER.with_name("Knights.esp").is_file(), reason="needs the game")
def test_the_relics_of_the_crusader_are_known():
    files = MASTER, ["Knights.esp"]
    assert commerce.weights(*files)["01000EBB"] > 0 and "01000EBB" not in commerce.weights(MASTER)
    assert magic.catalog(*files).describe("01000E25")["name"] == "Lay Hands"
    old, new = contents.load(MASTER), contents.load(*files)
    assert old.keys() < new.keys()


@pytest.mark.skipif(not MASTER.with_name("Knights.esp").is_file(), reason="needs the game")
def test_the_quests_of_a_plugin_are_known_with_their_talk():
    files = MASTER, ["Knights.esp"]
    shield = 0x01002D3C
    old, new = quest_log.catalog(MASTER), quest_log.catalog(*files)
    assert old.items() <= new.items() and new[shield].title == "Wisdom of the Ages"
    assert shield in quest_targets.load(*files)
    assert dialogue_gates.catalog(*files).stirs["sir henrik", "fort bulwark"]
