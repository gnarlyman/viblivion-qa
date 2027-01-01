"""AI-493: what lets her breathe is used before a walk ends for want of air."""

from types import SimpleNamespace

import pytest

from vibqa.play import breath, combat_magic, danger, onward, skills, wayside

SEA = {"name": "Weak Potion of the Sea", "kind": "potion", "effects": [
    {"effect": "Water Breathing", "range": "self", "hostile": False, "detrimental": False, "magnitude": 0}]}
BUOYANCY = {"name": "Buoyancy", "kind": "spell", "effects": [
    *SEA["effects"], {"effect": "Feather", "range": "self", "hostile": False, "detrimental": True}]}
POISON = {"name": "Odd Brew", "kind": "potion", "effects": [
    *SEA["effects"], {"effect": "Damage Health", "range": "self", "hostile": True, "detrimental": True}]}
WORKING = {"code": "WABR", "active": 1, "state": "timed", "remaining_s": 30}
KNOWN = {"00000001": SEA, "00000002": BUOYANCY, "00000003": POISON}


def _diver(monkeypatch, *, air=9.0, items=(), spells=(), works=True):
    magic = SimpleNamespace(describe=lambda i: KNOWN.get(i, {}))
    s = SimpleNamespace(new_game=True, seq=0, log=[], magic=magic)
    s.cur = {"mode": 1, "hp": 200, "pos": [0, 0, 0], "cell_id": "000704CF",
             "body": {"underwater": 1, "breath": air, "breath_max": 33.7},
             "possessions": {"items": [{"id": i, "ft": 40, "count": 1} for i in items],
                             "spells": [{"id": i} for i in spells]}}

    def helped(what):
        s.log.append(what)
        if works:
            s.cur["possessions"]["effects"] = [WORKING]

    def drink(session, effect, *, fits, stock, names):
        assert effect == "Water Breathing" and stock() == 1
        assert fits({"category": "Potions", "label": "Weak Potion of the Sea"})
        assert not fits({"category": "Potions", "label": "Odd Brew"})
        helped("drink")

    monkeypatch.setattr(combat_magic, "drink", drink)
    monkeypatch.setattr(combat_magic, "select", lambda session, name: (True, 3, 40))
    s.step = lambda tf, kind: helped("cast") if kind == "breath_cast" else None
    return s


@pytest.mark.parametrize("items,spells,used", [
    (["00000001"], ["00000002"], ["drink"]), (["00000003"], ["00000002"], ["cast"]), ([], [], [])])
def test_a_potion_goes_before_a_spell_and_a_poison_is_left_alone(monkeypatch, items, spells, used):
    s = _diver(monkeypatch, items=items, spells=spells)
    assert breath.ends(s, s.cur) is (not used) and s.log == used
    assert breath.ends(s, s.cur) is (not used) and s.log == used  # it works: nothing more is used


def test_with_air_enough_nothing_is_used(monkeypatch):
    s = _diver(monkeypatch, air=20.0, items=["00000001"])
    assert not breath.ends(s, s.cur) and not s.log


@pytest.mark.parametrize("left,ends", [(135.0, False), (870.0, True), (None, True)])
def test_a_walk_that_is_nearly_there_goes_on(monkeypatch, left, ends):
    # onward_try_054 had 9.8 seconds of air left, and 870 to go.
    s = _diver(monkeypatch, air=9.8)
    assert breath.ends(s, s.cur, left=left) is ends


def test_a_spell_that_fails_is_tried_twice(monkeypatch):
    s = _diver(monkeypatch, spells=["00000002"], works=False)
    assert breath.ends(s, s.cur) and s.log == ["cast", "cast"]


@pytest.mark.parametrize("air,hazard", [(0.0, None), (5.0, "hp_drop")])
def test_drowning_ends_no_walk(air, hazard):
    before = {"mode": 1, "hp": 200, "cell_id": "000704CF", "pos": [0, 0, 0], "body": {}}
    after = {**before, "hp": 180, "body": {"underwater": 1, "breath": air, "breath_max": 33.7}}
    assert danger.travel_hazard(before, after) == hazard


def test_she_rises_as_long_as_it_takes():
    assert skills.SURFACE_MAX_FRAMES >= 1300 / breath.PACE * 60


SILENT = {"code": "SLNC", "active": True, "state": "ongoing", "remaining_s": None}
HATCH, CHEST, BARREL = "000706AF", "00088DB5", "00088DB9"


def _shaft(monkeypatch, *, air=20.0, at=(4739, 1792, 4981), items=(), effects=()):
    """The Test of Courage: a chest with a potion half way down, a barrel without one, a hatch at the foot."""
    s = _diver(monkeypatch, air=air, items=items)
    s.cur.update(pos=list(at), rot=[0.0, 0.0], nearby_ok=True, nearby=[
        dict(ref="0x" + CHEST, base="0x00088D93", ft=23, pos=[4686, 1794, 4813], dead=0),
        dict(ref="0x" + BARREL, base="0x00088D94", ft=23, pos=[4700, 1794, 4900], dead=0),
        dict(ref="0x" + HATCH, base="0x00003543", ft=24, pos=[4006, 2288, 2739])])
    s.cur["possessions"]["effects"] = list(effects)
    s.holders = {"00088D93": frozenset({"00000001"}), "00088D94": frozenset({"00000003"})}
    s.names_index = SimpleNamespace(load_doors={HATCH}, lock_keys={}, reciprocal_lock_keys={})
    s.world = SimpleNamespace(water=lambda cell: 7552.0)
    return s


def test_a_potion_to_breathe_with_is_taken_on_the_way_down(monkeypatch):
    s = _shaft(monkeypatch)
    assert wayside.spot(s, s.cur, set())["ref"] == CHEST
    assert breath.beside(s, s.cur, {CHEST}, None) is None  # one visit
    s.cur["body"]["breath"] = 3.2
    assert breath.beside(s, s.cur, set(), None) is None  # no air left for it
    for has in ({"items": ["00000001"]}, {"effects": [WORKING]}):
        s = _shaft(monkeypatch, **has)
        assert breath.beside(s, s.cur, set(), None) is None


@pytest.mark.parametrize("goal,takes", [((4006, 2288, 2739), True), ((4800, 1800, 7700), False)])
def test_before_the_water_it_depends_on_where_she_goes(monkeypatch, goal, takes):
    s = _shaft(monkeypatch)
    s.cur["body"].update(underwater=0, breath=33.7)
    s.cur["cflags"] = 1  # a room
    assert bool(breath.beside(s, s.cur, set(), list(goal))) is takes


def test_a_drowning_swimmer_leaves_by_the_nearest_door_and_nobody_thinks_it_over(monkeypatch):
    s = _shaft(monkeypatch, air=5.3, at=(4091, 2314, 2806))
    seen = {"mode": "game"}
    assert [onward._air(s, seen)["action"] for _ in range(3)] == [{"type": "go_to", "ref": HATCH}] * 3
    assert onward._air(s, seen)["action"] == {"type": "surface"}  # it does not open
    s.cur["body"].update(underwater=0, breath=33.7)
    assert onward._air(s, seen) is None
    s.cur["body"].update(underwater=1, breath=5.3)
    s.cur["target"] = {"ref": "0x" + HATCH}
    assert onward._air(s, seen)["action"] == {"type": "activate"}
    s.names_index.lock_keys[HATCH] = "0000ABCD"  # and she has no key
    assert onward._air(s, seen)["action"] == {"type": "surface"}
    assert onward._air(_shaft(monkeypatch, air=20.0), seen) is None


@pytest.mark.parametrize("z, roof, goes", [
    (2806, False, "go_to"),  # deep down: the hatch is much nearer than the air
    (4530, False, "surface"),  # just under it
    (4530, True, "go_to")])  # but a ceiling is in between
def test_she_goes_where_the_air_is_nearer(monkeypatch, z, roof, goes):
    s = _shaft(monkeypatch, air=5.3, at=(4091, 2314, z))
    s.world = SimpleNamespace(water=lambda cell: 4640.0)
    monkeypatch.setattr(breath.P, "nearby_raw", lambda obs: [
        {"type": "DOOR", "ref": HATCH, "pos": [4091, 2314 + 720, z], "dist": 720.0}])
    if roof:
        s._air_tries = {"roof": 1}
    assert breath.due(s, s.cur)
    assert breath.rescue(s, s.cur)["action"]["type"] == goes


def test_a_rescue_is_due_only_while_there_is_something_left_to_try(monkeypatch):
    s = _shaft(monkeypatch, air=5.3)
    assert breath.held(s.cur) and breath.due(s, s.cur)
    s._air_tries = {"up": breath.DOOR_TRIES}
    assert not breath.due(s, s.cur)
    s.cur["possessions"]["effects"] = [WORKING]
    assert not breath.held(s.cur) and not breath.short(s.cur)
    assert not breath.due(s, {**s.cur, "body": {"underwater": 0, "breath": 33.7}})


def test_the_silenced_cast_nothing(monkeypatch):
    s = _diver(monkeypatch, spells=["00000002"])
    s.cur["possessions"]["effects"] = [SILENT]
    assert breath.ends(s, s.cur) and s.log == []
    monkeypatch.undo()
    assert combat_magic.select(s, "Buoyancy") == (False, 0, 0)
    assert not combat_magic.silenced({"possessions": {"effects": [
        {**SILENT, "state": "timed", "remaining_s": 0.0}, {**SILENT, "active": False}]}})


def _on_the_bed(monkeypatch, air, z=-419.0, **more):
    """vanilla_new_evil_010, on its way over the Niben."""
    s = _diver(monkeypatch, air=air, **more)
    s.cur["cell_id"], s.cur["cflags"], s.cur["pos"] = "00005E0F", 0, [76852.0, -3192.0, z]
    s.world = SimpleNamespace(water=lambda cell: 0.0)
    return s


@pytest.mark.parametrize("air, z, ends", [(9.0, -419.0, False), (8.2, -419.0, True), (8.2, -200.0, False)])
def test_under_the_open_sky_she_leaves_in_time_for_the_way_up(monkeypatch, air, z, ends):
    s = _on_the_bed(monkeypatch, air, z)
    s.cur["body"]["breath_max"] = 19.3
    assert breath.ends(s, s.cur, left=5000.0) is ends


def test_deep_down_her_spell_is_cast_while_there_is_still_time_to_get_up(monkeypatch):
    """batch1_knight_200 knew Buoyancy. By the share of air alone its turn came too late."""
    s = _on_the_bed(monkeypatch, 18.0, z=-700.0, spells=["00000002"])
    assert breath.ends(s, s.cur) is False and s.log == []
    s.cur["body"]["breath"] = 22.5
    assert breath.ends(s, s.cur) is False and s.log == ["cast"]
    s = _on_the_bed(monkeypatch, 22.5, z=-700.0, items=["00000001"])
    assert not breath.ends(s, s.cur, left=1000.0) and s.log == []  # nearly there: the potion is kept


def test_with_no_time_to_spare_nothing_is_tried_on_the_way_up(monkeypatch):
    s = _on_the_bed(monkeypatch, 8.0, items=["00000001"], spells=["00000002"])
    assert breath.ends(s, s.cur, left=5000.0) and not s.log


@pytest.mark.parametrize(("z", "works", "used"), [(-3030.0, True, 1), (-3030.0, False, breath.CASTS), (
    -1500.0, True, 0)])
def test_too_deep_for_her_air_the_spell_is_the_way_up(monkeypatch, z, works, used):
    """batch1_knight_215, seq 23735: 23 seconds of air at the door of the Bravil Wizard's Grotto."""
    s = _on_the_bed(monkeypatch, 23.0, z=z, spells=["00000002"], works=works)
    s.cur["hp"] = 465.0
    monkeypatch.setattr(breath, "fetch", lambda session: s.log.append("fetch") or works)
    for _ in range(5):
        assert breath.helped(s, s.cur) is (works and used > 0)
        if works and used:
            s.cur["possessions"]["effects"] = [WORKING]
            assert not breath.helped(s, s.cur)
            break
    assert s.log == ["fetch"] * used


def test_a_spell_that_the_game_refuses_is_not_tried_again(monkeypatch):
    s = _diver(monkeypatch, spells=["00000002"], works=False)
    s.cur["hud"] = ["Your Skill level is too low"]
    assert breath.ends(s, s.cur) and breath.ends(s, s.cur) and s.log == ["cast"]
