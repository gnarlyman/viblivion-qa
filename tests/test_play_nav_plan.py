"""One search tells the way through doors, switches and ledges, from anywhere to anywhere."""

from types import SimpleNamespace

from vibqa.play import floorroute, navgrid, vision
from vibqa.play import world as W
from vibqa.play.nav import NoWay, Way, ask
from vibqa.play.nav.plan import OPENS, Can


def doors(nav, world, cell, pos, goal_cell, goal, can=None):
    """The steps of the way, in the words of a result. None: no way leads there."""
    world.atlas.walk_on(nav)
    way = world.atlas.plan((cell, pos), (goal_cell, goal), can)
    return ask.steps(SimpleNamespace(world=world), way, pos) if isinstance(way, Way) else None


def _record(ref, cell, at, link, name="Gate"):
    return W._Record(ref, cell, "DOOR", name, at, link, (*at, 0.0))


def test_of_doors_to_one_place_the_nearest_on_foot_comes_first():
    """Both are in sight, and a wall is before the nearer one."""
    near, far = (300.0, 0.0, 0.0), (0.0, 700.0, 0.0)
    world = W.World({1: W._Cell("Hall", None, None), 2: W._Cell("Yard", None, None)}, {}, [
        _record(0x81, 1, near, 0x91), _record(0x91, 2, near, 0x81),
        _record(0x82, 1, far, 0x92), _record(0x92, 2, far, 0x82)])
    grid = navgrid.NavGrid([(0.0, 0.0, 0.0), far, (400.0, 700.0, 0.0), (400.0, 0.0, 0.0), near],
                           [[1], [0, 2], [1, 3], [2, 4], [3]])
    s = SimpleNamespace(
        world=world, nav=SimpleNamespace(for_cell={1: grid}.get, for_world=lambda _: None), new_game=True,
        stuck_targets={}, name_of=lambda *_: "Gate", cur={
            "cell_id": "00000001", "pos": [0.0, 0.0, 0.0], "yaw": 0.0, "cflags": 1, "mode": 1,
            "nearby": [dict(ref=ref, ft=24, pos=list(at)) for ref, at in (("81", near), ("82", far))]})
    hits = vision.survey(s, "path to Gate")
    assert [(h["ref"], h["route_length"]) for h in hits[:2]] == [("00000082", 700), ("00000081", 1900)]


CITY, SHOP, CAVE = 1, 2, 3


def _town(**more):
    """A shop and a cave with two doors each, 9,000 apart, on a land with one long path."""
    ends = [(0.0, 0.0, 0.0), (9000.0, 0.0, 0.0)]
    rows = [row for n, (room, x) in enumerate(((SHOP, 100.0), (CAVE, 300.0))) for k, (at, inner) in enumerate(
        zip(ends, ((0.0, 0.0, 0.0), (200.0, 0.0, 0.0)), strict=True)) for row in (
            _record(16 * (n + 1) + 2 * k, CITY, (at[0] + x, 0.0, 0.0), 16 * (n + 1) + 2 * k + 1),
            _record(16 * (n + 1) + 2 * k + 1, room, inner, 16 * (n + 1) + 2 * k))]
    cells = {CITY: W._Cell("", 0x3C, (0, 0)), SHOP: W._Cell("Shop", None, None),
             CAVE: W._Cell("Cave", None, None)}
    points = [(500.0 * n, 0.0, 0.0) for n in range(20)]
    land = navgrid.NavGrid(points, [[m for m in (n - 1, n + 1) if 0 <= m < 20] for n in range(20)])
    world = W.World(cells, {0x3C: "Tamriel"}, rows, **more)
    return SimpleNamespace(for_cell=lambda _: None, for_world={0x3C: land}.get), world


GOAL = (CITY, (9500.0, 0.0, 0.0))


def _refs(way):
    return [rec.ref for rec, _ in way.steps]


def test_a_room_with_two_doors_is_a_way_through_only_when_that_is_much_shorter():
    nav, world = _town()
    world.atlas.walk_on(nav)
    way = world.atlas.plan((CITY, (0.0, 0.0, 0.0)), GOAL)
    assert _refs(way) == [0x10, 0x13] and way.walk == 900 and way.first == 100
    nav, world = _town(owners={f"{SHOP:08X}": [7, 0]})  # somebody lives there
    world.atlas.walk_on(nav)
    assert _refs(world.atlas.plan((CITY, (0.0, 0.0, 0.0)), GOAL)) == [0x20, 0x23]
    near = world.atlas.plan((CITY, (0.0, 0.0, 0.0)), (CITY, (3000.0, 0.0, 0.0)))
    assert near.steps == () and near.walk == 3000


def test_a_door_she_must_not_take_is_no_way_and_a_locked_one_the_last_choice():
    nav, world = _town()
    world.atlas.walk_on(nav)
    here = CITY, (0.0, 0.0, 0.0)
    assert _refs(world.atlas.plan(here, GOAL, Can(shut=frozenset({0x10})))) == [0x20, 0x23]
    shut = Can(shut=frozenset({0x10, 0x20}))
    assert world.atlas.plan(here, GOAL, shut).steps == ()
    assert _refs(world.atlas.plan(here, (SHOP, None), shut)) == [0x12]
    every = Can(shut=frozenset({0x10, 0x12}))
    assert world.atlas.plan(here, (SHOP, None), every) == NoWay("cut_off", 0, None)
    lock = world._by_ref[0x10]._replace(mapped_lock=True)
    rest = [rec for rec in world._by_ref.values() if rec.ref != 0x10]
    world = W.World(world._cells, world._worlds, [lock, *rest])
    world.atlas.walk_on(nav)
    assert _refs(world.atlas.plan(here, GOAL)) == [0x20, 0x23]
    door = SimpleNamespace(ref="0x00000010", is_door=True, locked=False)
    seen = SimpleNamespace(locks=[door])  # the game says that it stands open
    assert _refs(world.atlas.plan(here, GOAL, snapshot=seen)) == [0x10, 0x13]
    door.locked = None  # that nobody knows
    assert _refs(world.atlas.plan(here, GOAL, snapshot=seen)) == [0x20, 0x23]
    # With the lock on the other side the game says that the door itself has none.
    world = W.World(world._cells, world._worlds, [lock._replace(lock_beyond=True), *rest])
    world.atlas.walk_on(nav)
    door.locked = False
    assert _refs(world.atlas.plan(here, GOAL, snapshot=seen)) == [0x20, 0x23]
    been = Can(unlocked=frozenset({0x10}))  # she has seen it open
    assert _refs(world.atlas.plan(here, GOAL, been, snapshot=seen)) == [0x10, 0x13]


def test_no_way_names_the_door_that_leads_nearest():
    """Two floors of a tower that nothing joins, and a cellar with a door to the lower one."""
    tower = navgrid.NavGrid([(0.0, 0.0, 0.0), (500.0, 0.0, 0.0), (0.0, 0.0, 1000.0)], [[1], [0], []])
    cellar = navgrid.NavGrid([(0.0, 0.0, 0.0), (500.0, 0.0, 0.0)], [[1], [0]])
    world = W.World({1: W._Cell("Tower", None, None), 2: W._Cell("Cellar", None, None)}, {}, [
        _record(10, 1, (500.0, 0.0, 0.0), 11), _record(11, 2, (500.0, 0.0, 0.0), 10)])
    world.atlas.walk_on(SimpleNamespace(for_cell={1: tower, 2: cellar}.get, for_world=lambda _: None))
    way = world.atlas.plan((2, (0.0, 0.0, 0.0)), (1, (0.0, 0.0, 1000.0)))
    assert way == NoWay("cut_off", 1000, "0000000B")


def test_two_rooms_send_her_the_same_way():
    """batch1_knight_131 in Castle Skingrad: in the hall the door to the Count is near only for a bird. The
    yard sent her into the hall for it, and the hall out into the yard, for the other door (AI-949)."""
    hall, yard, manor = 1, 2, 3
    u = [(0.0, 0.0, 0.0), (1500.0, 0.0, 0.0), (1500.0, 300.0, 0.0), (0.0, 300.0, 0.0)]
    cells = {n: W._Cell(name, None, None) for n, name in ((hall, "Hall"), (yard, "Yard"), (manor, "Manor"))}
    world = W.World(cells, {}, [
        _record(0x11, hall, u[0], 0x21), _record(0x21, yard, (0.0, 0.0, 0.0), 0x11),
        _record(0x13, hall, u[3], 0x31), _record(0x31, manor, (0.0, 0.0, 0.0), 0x13),
        _record(0x23, yard, (0.0, 1000.0, 0.0), 0x32), _record(0x32, manor, (900.0, 0.0, 0.0), 0x23)])
    grids = {hall: navgrid.NavGrid(u, [[1], [0, 2], [1, 3], [2]]),
             yard: navgrid.NavGrid([(0.0, 0.0, 0.0), (0.0, 1000.0, 0.0)], [[1], [0]])}
    world.atlas.walk_on(SimpleNamespace(for_cell=grids.get, for_world=lambda _: None))
    count = manor, None
    assert _refs(world.atlas.plan((yard, (0.0, 0.0, 0.0)), count)) == [0x23]
    assert _refs(world.atlas.plan((hall, u[0]), count)) == [0x11, 0x23]
    assert _refs(world.atlas.plan((hall, u[2]), count)) == [0x13]


def test_two_halves_of_a_town_send_her_the_same_way():
    """batch1_neutral_178 on the way to Thadon went to and fro through the gate between Bliss and Crucible: in
    either half the palace looked nearer from the other one, which was measured as a bird flies."""
    bliss, crucible, palace = 0x3C, 0x3D, 3
    u = [(0.0, 0.0, 0.0), (3000.0, 0.0, 0.0), (3000.0, 1000.0, 0.0), (0.0, 1000.0, 0.0)]
    cells = {1: W._Cell("", bliss, (0, 0)), 2: W._Cell("", crucible, (0, 0)),
             palace: W._Cell("Palace", None, None)}
    world = W.World(cells, {bliss: "Bliss", crucible: "Crucible"}, [
        _record(0x11, 1, u[0], 0x21), _record(0x21, 2, u[0], 0x11),
        _record(0x13, 1, u[3], 0x31), _record(0x31, palace, (0.0, 0.0, 0.0), 0x13),
        _record(0x23, 2, u[3], 0x33), _record(0x33, palace, (100.0, 0.0, 0.0), 0x23)])
    world.in_pieces = {bliss, crucible}
    lands = {land: navgrid.NavGrid(u, [[1], [0, 2], [1, 3], [2]]) for land in (bliss, crucible)}
    world.atlas.walk_on(SimpleNamespace(for_cell=lambda _: None, for_world=lands.get, told={}))
    hall = palace, (50.0, 0.0, 0.0)
    assert _refs(world.atlas.plan((1, (10.0, 0.0, 0.0)), hall)) == [0x13]
    assert _refs(world.atlas.plan((2, (10.0, 0.0, 0.0)), hall)) == [0x23]


def test_a_floor_that_something_has_to_open_first_is_the_last_choice_but_a_way():
    """The door to the cellar of the Priory is below stairs that a ring opens. No path is on that floor."""
    hall = navgrid.NavGrid([(0.0, 0.0, 0.0), (500.0, 0.0, 0.0)], [[1], [0]])
    cellar = navgrid.NavGrid([(0.0, 0.0, 0.0), (500.0, 0.0, 0.0)], [[1], [0]])
    below = (300.0, 0.0, -200.0)
    floors = SimpleNamespace(nodes={0: [0, 1]}, at=lambda p: 1 if p[2] < -100.0 else 0)
    floorroute.on_floors(hall, floors)
    rows = [_record(10, 1, below, 11), _record(11, 2, (0.0, 0.0, 0.0), 10)]
    cells = {n: W._Cell(name, None, None) for n, name in enumerate(("Hall", "Cellar", "Yard"), 1)}
    world = W.World(cells, {}, rows)
    nav = SimpleNamespace(for_cell={1: hall, 2: cellar}.get, for_world=lambda _: None)
    world.atlas.walk_on(nav)
    here, there = (1, (0.0, 0.0, 0.0)), (2, (500.0, 0.0, 0.0))
    way = world.atlas.plan(here, there)
    assert _refs(way) == [10] and way.unsure == OPENS
    # Where another door leads there, however far round, that one is the way.
    round_about = [_record(12, 1, (500.0, 0.0, 0.0), 13), _record(13, 3, (0.0, 0.0, 0.0), 12),
                   _record(14, 3, (9000.0, 0.0, 0.0), 15), _record(15, 2, (500.0, 0.0, 0.0), 14)]
    world = W.World(cells, {}, [*rows, *round_about])
    world.atlas.walk_on(nav)
    way = world.atlas.plan(here, there)
    assert _refs(way) == [12, 14] and not way.unsure
