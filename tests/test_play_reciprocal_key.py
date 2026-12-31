import struct

import pytest

from vibqa.play import esm_names

_A, _B, _KEY = "00000101", "00000102", "00000041"


def _sub(tag, data):
    return struct.pack("<4sH", tag, len(data)) + data


def test_carried_reciprocal_key_is_advisory_and_does_not_erase_a_warning():
    from types import SimpleNamespace

    from vibqa.play import esm_names, skills

    ref, key = "00000102", "00000041"
    names = esm_names.NameIndex(names={key: "Study Key"}, reciprocal_lock_keys={ref: key})
    session = SimpleNamespace(names_index=names, name_of=names.name_of)
    obs = {"crime_warning": True, "possessions": {"items": [{"id": key, "count": 1}]}}
    assert skills.lock_hint(session, obs, ref) == {
        "id": key, "name": "Study Key", "carried": True, "source": "opposite side of paired door",
    }
    assert obs["crime_warning"] is True and skills.lock_key(session, obs, ref) is None
    obs["possessions"]["items"].clear()
    assert skills.lock_hint(session, obs, ref)["carried"] is None
    obs["possessions"]["items_complete"] = True
    assert skills.lock_hint(session, obs, ref)["carried"] is False
    assert skills.lock_hint(session, obs, "00000444") is None


def _record(kind, form, *fields, flags=0):
    data = b"".join(fields)
    return struct.pack("<4sIII4x", kind, len(data), flags, form) + data


def _group(label, kind, *records):
    data = b"".join(records)
    return struct.pack("<4sI4sI4x", b"GRUP", 20 + len(data), label, kind) + data


def _form(tag, form):
    return _sub(tag, struct.pack("<I", form))


def _teleport(ref):
    return _sub(b"XTEL", struct.pack("<I6f", ref, 0, 0, 0, 0, 0, 0))


def _lock(key):
    return _sub(b"XLOC", struct.pack("<III", 10, key, 0))


def _master(tmp_path, *, control=None):
    a_fields = [_form(b"NAME", 0x40), _teleport(0x102)]
    b_fields = [_form(b"NAME", 0x40), _teleport(0x101), _lock(0x41)]
    if control == "one_way":
        b_fields.pop(1)
    elif control == "same_endpoint":
        a_fields[1] = _teleport(0x101)
    elif control == "conflicting_destination":
        a_fields.insert(1, _teleport(0x103))
    elif control == "conflicting_source_lock":
        a_fields.append(_lock(0))
    elif control == "conflicting_partner_lock":
        b_fields.insert(2, _lock(0x42))
    elif control == "unknown_key":
        b_fields[-1] = _lock(0x43)
    elif control == "unknown_base":
        b_fields[0] = _form(b"NAME", 0x43)
    elif control == "incomplete_link":
        b_fields[1] = _form(b"XTEL", 0x101)
    elif control == "direct":
        a_fields.append(_lock(0x42))

    def cell(form, *refs):
        return _record(b"CELL", form), _group(struct.pack("<I", form), 6, *refs)

    a = _record(b"REFR", 0x101, *a_fields)
    b = _record(b"REFR", 0x102, *b_fields, flags=0x20 if control == "deleted_partner" else 0)
    esm = tmp_path / "Fixture.esm"
    esm.write_bytes(b"".join((
        _record(b"TES4", 0),
        _group(b"DOOR", 0, _record(b"DOOR", 0x40, _sub(b"FULL", b"Door\x00"))),
        _group(b"KEYM", 0, _record(b"KEYM", 0x41, _sub(b"FULL", b"Key\x00")), _record(b"KEYM", 0x42)),
        _group(b"CELL", 0, *cell(0x201, a), *cell(0x202, b)),
    )))
    return esm


def test_advisory_lookup_leaves_direct_keys_unchanged_and_round_trips_cache(tmp_path, monkeypatch):
    path = _master(tmp_path)
    cache = tmp_path / "cache"
    index = esm_names.load_index(path, cache)
    assert index.lock_keys == {_B: _KEY}
    assert index.reciprocal_lock_keys == {_A: _KEY}
    assert esm_names.reciprocal_key(index, _A) == esm_names.reciprocal_key(index, _B) == _KEY
    assert esm_names.reciprocal_key(index, "00000199") is None
    assert esm_names.reciprocal_key(None, _A) is None
    monkeypatch.setattr(esm_names, "build_index", lambda _: pytest.fail("cached index was not loaded"))
    assert esm_names.load_index(path, cache) == index


@pytest.mark.parametrize("control", [
    "one_way", "same_endpoint", "conflicting_destination", "conflicting_source_lock",
    "conflicting_partner_lock", "unknown_key", "unknown_base", "incomplete_link", "deleted_partner",
])
def test_reciprocal_evidence_fails_closed(tmp_path, control):
    index = esm_names.build_index(_master(tmp_path, control=control))
    assert esm_names.reciprocal_key(index, _A) is None


def test_direct_key_takes_precedence(tmp_path):
    index = esm_names.build_index(_master(tmp_path, control="direct"))
    assert index.reciprocal_lock_keys == {}
    assert esm_names.reciprocal_key(index, _A) == "00000042"
    assert esm_names.reciprocal_key(index, _B) == _KEY


def test_a_door_nobody_can_open_is_no_way(tmp_path):
    # The ghosts of Sancre Tor have a door of their own behind a wall of the Catacombs (AI-629).
    links = {1: 2, 2: 1}
    dead = _sub(b"XLOC", struct.pack("<III", 100, 0, 0))

    def sealed(here, there=(), scripted=(), data=(), guild=()):
        state = {ref: esm_names.lock_state(dict(fields)) for ref, fields in ((1, here), (2, there))}
        return esm_names.sealed_doors(state, links, {1: 7, 2: 8}.get, set(scripted), data, tmp_path,
                                      set(guild))

    lock = (b"XLOC", struct.pack("<III", 100, 0, 0))
    assert dead.endswith(lock[1]) and sealed([lock]) == {1, 2}  # both sides share the lock
    assert sealed([(b"XLOC", struct.pack("<III", 100, 0x41, 0))]) == set()  # there is a key
    assert sealed([(b"XLOC", struct.pack("<III", 80, 0, 0))]) == set()  # a pick will do
    assert sealed([lock], scripted=[7]) == set() and sealed([lock], scripted=[8]) == set()
    # The houses of the Arcane University open to members of the Guild, whichever side is its own (AI-687).
    assert sealed([lock], guild=[1]) == set() and sealed([lock], guild=[2]) == set()
    named = [(b"EDID", b"GhostDoor\0")]
    own = _sub(b"EDID", b"GhostDoor\0")
    assert sealed([lock], named, data=[own]) == {1, 2}  # only its own record has the name
    assert sealed([lock], named, data=[own + b" begin ghostdoor.unlock end"]) == set()
    # An add-on may have a record for it as well. Its script may open it.
    assert sealed([lock], named, data=[own, own]) == {1, 2}
    assert sealed([lock], named, data=[own, b"begin ghostdoor.unlock end"]) == set()
    (tmp_path / "Orrery.esp").write_bytes(b"TES4" + bytes(16) + b"REFR" + bytes(8) + struct.pack("<I", 1))
    assert sealed([lock]) == {2}


def test_a_lock_is_none_for_whoever_has_the_key_or_has_seen_it_open():
    from types import SimpleNamespace

    from vibqa.play.nav import ask
    from vibqa.play.nav.memory import door_memory

    names = esm_names.NameIndex(lock_keys={_B: _KEY}, reciprocal_lock_keys={_A: _KEY})
    session = SimpleNamespace(names_index=names, cur={"possessions": {"items": [{"id": _KEY, "count": 0}]}})
    assert ask._opens(session) == set()
    door_memory(session).seen_open.add("00000300")
    session.cur["possessions"]["items"][0]["count"] = 1
    assert ask._opens(session) == {0x101, 0x102, 0x300}
