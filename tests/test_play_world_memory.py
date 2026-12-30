"""Session-owned world facts, shared observations, and the save boundary."""

from types import SimpleNamespace

from vibqa.play import attackers, books, deadly, footing, levers, locks, navguide, tracker, whereabouts
from vibqa.play.state import WorldMemory, world_memory


class Session:
    __slots__ = ("world_memory", "world", "_stash", "_door_hops", "master", "cache")


def test_slotted_client_adopts_seeded_hops_and_keeps_only_recent_landings():
    s = Session()
    s.world = SimpleNamespace(door_link=lambda used: "00000022")
    seed = s._door_hops = []
    before = {"cell_id": "A", "pos": [0, 0, 0], "target": {"ref": "00000021", "form_type": 24}}
    for frame in range(navguide.DOOR_HOPS_MAX + 2):
        navguide.note_door_hop(s, before, {"cell_id": "A", "pos": [700, 0, 0], "world_frame": frame})
    assert s.world_memory.door_hops is seed
    assert len(seed) == navguide.DOOR_HOPS_MAX
    assert navguide.door_hop_at(s, "A", [705, 0, 0]) is seed[-1]
    assert navguide.door_hop_at(s, "B", [705, 0, 0]) is None
    assert navguide.door_hop_at(Session(), "A", [705, 0, 0]) is None


def test_legacy_aliases_follow_replacement_and_eviction():
    s = SimpleNamespace(_left={"a": "gate"}, _held_up=[], _solid=None, goals={"count": 4})
    memory = world_memory(s)
    assert isinstance(memory, WorldMemory)
    assert whereabouts.left(s, "a") == "gate"
    assert memory.held_up is s._held_up
    assert tracker.memory(s) is s.goals
    s._left = {"b": "hall"}
    assert whereabouts.left(s, "b") == "hall"
    memory.stretch = (("A", [10, 20]), [0, 0], False)
    assert s._stretch is memory.stretch
    del s._stretch
    assert memory.stretch is None
    assert memory.solid is None


def test_failed_solid_load_is_cached_once_per_session(monkeypatch):
    calls = []

    def load(master, cache):
        calls.append((master, cache))
        raise OSError

    monkeypatch.setattr(footing.solid, "load", load)
    s = Session()
    s.master, s.cache = "esm", "local"
    assert footing._placed(s) is None
    assert footing._placed(s) is None
    assert calls == [("esm", "local")]


def test_stash_takes_priority_over_session_ledgers_and_survives_handover():
    s, other = Session(), Session()
    memory = world_memory(s)
    assert tracker.memory(s) is memory.goals
    assert locks._shut(s) is memory.locked_chests
    assert levers._known(s) is memory.gates
    tracker.memory(s)["count"] = 8
    assert tracker.memory(other)["count"] == 0
    s._stash = other._stash = {}
    tracker.memory(s)["count"] = 7
    locks._shut(s)["box"] = ["hard"]
    levers._known(s)["gate"] = {"open": True}
    books.note(s, "00000001")
    assert tracker.memory(other)["count"] == 7
    assert locks._shut(other)["box"] == ["hard"]
    assert levers._known(other)["gate"]["open"]
    assert books.read(other) == {"00000001"}
    assert not other.world_memory.books_read
    assert memory.goals["count"] == 8


def test_new_save_supersedes_only_known_sightings(monkeypatch, tmp_path):
    s = Session()
    s._stash = {"hours": 7.5}
    memory = world_memory(s)
    memory.left.update({"0000000A": "gate", "0000000B": "bridge"})
    memory.missed[10] = (7.0, ())
    monkeypatch.setattr(whereabouts, "read", lambda path: lambda ref: object() if ref == 10 else None)
    whereabouts.saved(s, tmp_path / "new.ess")
    assert memory.last_save == (tmp_path / "new.ess", 7.5)
    assert not memory.missed
    assert memory.left == {"0000000B": "bridge"}


def test_attack_evidence_and_stride_history_do_not_leak_across_sessions():
    s = Session()
    foe = {"ft": 35, "dead": 0, "ref": "000000AA", "hostile": 1, "pos": [10, 0, 0]}
    attackers.observe(s, {"hp": 80, "pos": [0, 0, 0], "nearby": []})
    attackers.observe(s, {"hp": 75, "pos": [0, 0, 0], "nearby": [foe]})
    assert attackers.outstanding(s)["000000AA"]["reason"] == "inferred_hit_in_reach"
    assert not attackers.outstanding(Session())
    attackers.observe(s, {"nearby": [{**foe, "dead": 1}]})
    assert not attackers.outstanding(s)
    for i in range(deadly.STRIDES + 5):
        deadly.pace(s, {"cell_id": "A", "pos": [10 * i, 0, 0], "world_frame": 10 * i})
    assert len(s.world_memory.strides) == deadly.STRIDES
    assert not world_memory(Session()).strides


def test_world_indices_belong_to_their_world():
    from vibqa.play.world import World

    first, second = World({}, {}, []), World({}, {}, [])
    person = SimpleNamespace(ref=17)
    first._absent["town"].append(person)
    first._cells[5] = SimpleNamespace(world=2, grid=(-2, 3))
    assert first._person_record(17) is person
    assert first._grid_cell(2, (-2, 3)) == 5
    assert second._person_record(17) is None
    assert second._grid_cell(2, (-2, 3)) is None


def test_checkpoint_restores_progress_without_sharing_transient_memory(tmp_path):
    from tests.test_play_clean_nodes import _fixture
    from vibqa.play import checkpoints
    from vibqa.play.progress import Progress

    node, _ = _fixture(tmp_path, "title", plan=None)
    initial, restored = Progress(), Progress()
    initial.opened_books.add("00000001")
    expected = checkpoints.clean_progress(tmp_path, node, visits=initial)
    assert checkpoints.clean_progress(tmp_path, node, visits=restored) == expected
    assert "00000001" in restored.opened_books
    assert restored.opened_books is not initial.opened_books


def test_waypoint_and_plant_attempts_are_shared_with_the_ui_in_either_order():
    from vibqa.play.ui.memory import ui_memory

    for first in (ui_memory, world_memory):
        s = SimpleNamespace()
        first(s)
        ui, memory = ui_memory(s), world_memory(s)
        memory.wayside_tried.add("chest")
        ui.plants_tried.add("flax")
        assert "chest" in ui.wayside_tried
        assert "flax" in memory.gathered_plants
        ui.wayside_tried.clear()
        assert not memory.wayside_tried
