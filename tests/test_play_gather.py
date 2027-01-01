"""The gather action: one model turn sweeps nearby wild plants (AI-274)."""

from types import SimpleNamespace

import pytest

from vibqa.play import gather, loot, preparation, skills, wayside
from vibqa.play import protocol as P
from vibqa.play.ui.memory import ui_memory

FLOR = next(k for k, v in P.FORM_TYPES.items() if v == "FLOR")


def test_gather_visits_each_unpicked_plant_nearest_first_and_counts_the_yield(monkeypatch):
    plants = [
        {"ref": "00000B01", "base": "0000F001", "ft": FLOR, "pos": [300.0, 0.0, 0.0]},
        {"ref": "00000B02", "base": "0000F001", "ft": FLOR, "pos": [100.0, 0.0, 0.0]},
        {"ref": "00000B03", "base": "0000F002", "ft": FLOR, "pos": [9000.0, 0.0, 0.0]},  # too far
        # Picked before this session began: the game marks it.
        {"ref": "00000B04", "base": "0000F001", "ft": FLOR, "pos": [50.0, 0.0, 0.0], "destroyed": 1},
    ]
    items = {"count": 0}

    def cur():
        return {"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 100, "nearby": plants, "target": None,
                "possessions": {"items": [{"id": "000A7924", "ft": 25, "count": items["count"]}]}}

    s = SimpleNamespace(seq=1, cur=cur(), magic=SimpleNamespace(
        harvests={"0000F001": ("000A7924", "Aloe Vera"), "0000F002": ("000A7924", "Aloe Vera")},
        ingredients={"000A7924": ("Aloe Vera Leaves", [], ["Aloe Vera"])},
    ))
    order = []

    def go_to(session, ref):
        order.append(ref)
        session.cur = {**cur(), "target": {"ref": ref}}
        return {"outcome": "arrived", "steps": 1, "frames": 10}

    def step(turn, kind):
        items["count"] += 1
        s.cur = {**cur(), "frames_run": 5}
        return s.cur

    monkeypatch.setattr(skills, "go_to", go_to)
    monkeypatch.setattr(skills, "_target_ref", lambda obs: (obs.get("target") or {}).get("ref"))
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: None)
    s.step = step
    result = gather.gather(s)
    assert order == ["00000B02", "00000B01"]
    assert result["harvested"] == 2 and result["gained"] == {"Aloe Vera Leaves": 2}
    assert result["outcome"] == "none_left"
    assert gather.gather(s)["outcome"] == "no_plants"  # picked plants are not revisited


def test_nothing_is_picked_up_that_she_cannot_carry(monkeypatch):
    """life_01_035 had room for 0.45. Five herbs on the way, and it could not walk any more (AI-451)."""
    plant = {"ref": "00000B02", "base": "0000F001", "ft": FLOR, "pos": [100.0, 0.0, 0.0]}
    s = SimpleNamespace(seq=1, magic=SimpleNamespace(
        harvests={"0000F001": ("000A7924", "Aloe Vera")},
        ingredients={"000A7924": ("Aloe Vera Leaves", [], [])}))
    monkeypatch.setattr(preparation, "useful_ingredients", lambda session: {"Aloe Vera Leaves"})
    hammer = {"label": "Repair Hammer", "category": "loose"}
    s.apparel, s.name_of = None, lambda *a: ""

    def with_load(weight):
        s.cur = {"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 100, "nearby": [plant], "possessions": {
            "items": [], "items_complete": True, "carry_weight": weight, "carry_capacity": 260.0}}
        return bool(wayside.plants(s, s.cur)), loot.wanted(s, hammer, loot._Pack(s))

    assert with_load(200.0) == (True, "supply") and with_load(259.55) == (False, None)
    out = gather.gather(s)
    assert out["outcome"] == "no_room" and "carry nothing more" in out["hint"]


def test_heavy_food_is_left_and_nothing_overloads_her(monkeypatch):
    """life_01_037 took two watermelons and two pumpkins with room for 17, and stood still (AI-471)."""
    melon, herb = ({"ref": f"00000B0{i}", "base": f"0000F00{i}", "ft": FLOR, "pos": [100.0 * i, 0.0, 0.0]}
                   for i in (1, 2))
    rows = {"000336A0": ("Watermelon", [{"effect": "Restore Health"}], []),
            "000A7924": ("Aloe Vera Leaves", [{"effect": "Restore Health"}], [])}
    s = SimpleNamespace(seq=1, apparel=None, commerce={}, quest_names=(), _stash={}, saved_stats={},
                        weights={"000336A0": 5.0, "000A7924": 0.1}, magic=SimpleNamespace(
        harvests={"0000F001": ("000336A0", "Melon"), "0000F002": ("000A7924", "Aloe Vera")},
        ingredients=rows))
    s.name_of = lambda ref, base: rows[base][0]
    s.cur = {"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 100, "nearby": [melon, herb], "possessions": {
        "items": [], "items_complete": True, "carry_weight": 200.0, "carry_capacity": 260.0}}
    monkeypatch.setattr(preparation.belongings, "carried_pairs", lambda *a, **k: [])
    assert preparation.useful_ingredients(s) == {"Aloe Vera Leaves"}
    walked = []
    monkeypatch.setattr(skills, "go_to", lambda session, ref: walked.append(ref) or {"outcome": "timeout"})
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: None)
    gather.gather(s)
    assert walked == ["00000B02"]
    # One she asks for by name is picked, if she can carry it.
    s.gathered_plants = set()
    gather.gather(s, only="Watermelon")
    assert walked[1:] == ["00000B01"]
    s.gathered_plants, s.cur["possessions"]["carry_weight"] = set(), 257.0
    gather.gather(s, only="Watermelon")
    assert len(walked) == 2
    # And a thing lying about counts with what it weighs.
    monkeypatch.setattr(preparation, "useful_ingredients", lambda session: {"Watermelon"})
    loose = {"ref": "00000B09", "base": "000336A0", "type": "INGR"}
    assert not loot._loose(s, loose, loot._Pack(s))
    s.cur["possessions"]["carry_weight"] = 200.0
    assert loot._loose(s, loose, loot._Pack(s))


def test_an_empty_gather_walks_to_the_next_ground_and_sweeps_there(monkeypatch):
    """DeepSeek v15bn was told to travel to Gottshaw Inn while standing there."""
    plant = {"ref": "00000C01", "base": "0000F001", "ft": FLOR, "pos": [8000.0, 0.0, 0.0]}
    s = SimpleNamespace(seq=1, cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 100, "nearby": [],
                                    "possessions": {"items": []}},
                        magic=SimpleNamespace(harvests={"0000F001": ("000A7924", "Aloe Vera")},
                                              ingredients={}))
    ground = {"near": "Near Gottshaw Inn", "pos": [8000, 0, 0], "dist": 8000, "plants": {}}
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: ground)
    walks = []

    def travel(session, pos, door=None):
        walks.append(pos)
        x = 4000.0 if len(walks) == 1 else 7900.0  # the first walk stops partway
        session.cur = {**session.cur, "pos": [x, 0.0, 0.0], "nearby": [plant] if x > 7000 else []}
        return {"outcome": "timeout" if x < 7000 else "arrived", "steps": 3, "frames": 30}

    monkeypatch.setattr(skills, "travel", travel)
    monkeypatch.setattr(skills, "go_to", lambda session, ref: {"outcome": "timeout"})
    first = gather.gather(s)
    assert first["outcome"] == "walking_to_ground" and first["walked_to_ground"]["left"] == 4000
    assert s.gather_ground is ground  # the goal is kept, not re-chosen from the new spot
    second = gather.gather(s)
    assert second["walked_to_ground"]["outcome"] == "arrived" and second["plants_visited"] == 1
    assert s.gather_ground is None and ui_memory(s).swept_grounds == [[8000, 0, 0]]


@pytest.mark.parametrize("at, walked_to", [(2800.0, 9000), (4900.0, 4900)])
def test_a_ground_picked_from_its_edge_is_done_with(monkeypatch, at, walked_to):
    # AI-483: onward_try_045 was told of the next ground and walked back to the one it had just picked.
    s = SimpleNamespace(seq=1, cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 100, "nearby": []},
                        gather_ground={"near": "Fort Wariel", "pos": [at, 0, 0], "dist": at, "plants": {}})
    beyond = {"near": "Fort Wariel", "pos": [9000, 0, 0], "dist": 9000, "plants": {}}
    swept = iter(["none_left", "no_plants", "no_plants"])
    monkeypatch.setattr(gather, "_sweep", lambda session, only=None, ref=None: {
        "outcome": next(swept), "steps": 1, "frames": 1, "next_ground": beyond})
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: beyond)
    walks = []

    def travel(session, pos, door=None):
        walks.append(pos[0])
        session.cur = {**session.cur, "pos": pos}
        return {"outcome": "arrived"}

    monkeypatch.setattr(skills, "travel", travel)
    first = gather.gather(s)
    assert first["outcome"] == "none_left" and not walks
    assert first["next_ground"]["pos"][0] == walked_to  # it says where it will go
    assert ui_memory(s).swept_grounds == ([[at, 0, 0]] if at < 3000 else [])
    gather.gather(s)
    assert walks == [walked_to]


def test_a_ground_is_kept_when_somebody_speaks_to_her_on_the_way(monkeypatch):
    # life_01_017 was stopped by a refugee, and Dasek Moor was written off as out of reach.
    s = SimpleNamespace(seq=1, cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 100, "nearby": [],
                                    "possessions": {"items": []}},
                        magic=SimpleNamespace(harvests={}, ingredients={}))
    ground = {"near": "Near Dasek Moor", "pos": [3485, 0, 0], "dist": 3485, "plants": {}}
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: ground)
    monkeypatch.setattr(skills, "travel", lambda session, pos, door=None: {"outcome": "menu_opened"})
    out = gather.gather(s)
    assert out["outcome"] == "walking_to_ground" and "menu_opened" in out["hint"]
    assert s.gather_ground is ground and not ui_memory(s).swept_grounds


def test_plants_that_are_all_out_of_reach_do_not_hold_her(monkeypatch):
    # life_01_017 and onward_try_013: seven sweeps on two slopes, every walk stuck.
    plant = {"ref": "00000C01", "base": "0000F001", "ft": FLOR, "pos": [500.0, 0.0, 0.0]}
    s = SimpleNamespace(seq=1, cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 100, "nearby": [plant],
                                    "possessions": {"items": []}},
                        magic=SimpleNamespace(harvests={"0000F001": ("000A7924", "Bergamot")},
                                              ingredients={}))
    ground = {"near": "Near Skingrad", "pos": [9000, 0, 0], "dist": 9000, "plants": {},
              "hint": "Nothing left to pick here. "
                      "The way to the next ground (Near Skingrad): 9000 units on foot."}
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: ground)
    monkeypatch.setattr(skills, "go_to", lambda session, ref: {"outcome": "stuck", "frames": 9999})

    def travel(session, pos, door=None):
        session.cur = {**session.cur, "pos": [9000.0, 0.0, 0.0], "nearby": []}
        return {"outcome": "arrived"}

    monkeypatch.setattr(skills, "travel", travel)
    # life_01_018 decision 150: two mushrooms by the road, and it took the map to Kvatch for the next ones.
    first = gather.gather(s)
    assert first["outcome"] == "out_of_reach" and "walked_to_ground" not in first
    assert first["hint"].endswith("The way to the next ground (Near Skingrad): 9000 units on foot.")
    s.cur["nearby"] = [{**plant, "ref": "00000C02"}]
    assert gather.gather(s)["walked_to_ground"]["outcome"] == "arrived"


def test_a_far_or_stuck_gather_walk_is_given_up(monkeypatch):
    """Haiku v17bc called gather eight times from inside Skingrad for a ground 106,646 units away."""
    s = SimpleNamespace(seq=1, cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 100, "nearby": [],
                                    "possessions": {"items": []}},
                        magic=SimpleNamespace(harvests={}, ingredients={}))
    far = {"near": "Near Gottshaw Inn", "pos": [106646, 0, 0], "dist": 106646, "plants": {}}
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: far)
    monkeypatch.setattr(skills, "travel", lambda *a, **k: (_ for _ in ()).throw(AssertionError("walked")))
    out = gather.gather(s)
    assert out["outcome"] == "ground_too_far" and "Travel or fast travel" in out["hint"]
    near = {"near": "Near Skingrad", "pos": [9000, 0, 0], "dist": 9000, "plants": {}}
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: near)
    monkeypatch.setattr(skills, "travel", lambda session, pos, door=None: {"outcome": "stuck", "steps": 5})
    out = gather.gather(s)
    assert out["outcome"] == "ground_unreachable" and s.gather_ground is None
    assert ui_memory(s).swept_grounds == [[9000, 0, 0]]


def test_no_plant_is_picked_with_a_hostile_near(monkeypatch):
    # nat_01_s t2601: two foes at 562 closed in during the three seconds of picking, and took 17 health.
    plant = {"ref": "00000B02", "base": "0000F001", "ft": FLOR, "pos": [100.0, 0.0, 0.0]}
    s = SimpleNamespace(seq=1, cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 100, "nearby": [plant],
                                    "possessions": {"items": []}}, magic=SimpleNamespace(
        harvests={"0000F001": ("000A7924", "Aloe Vera")},
        ingredients={"000A7924": ("Aloe Vera Leaves", [], ["Aloe Vera"])}))
    s.step = lambda turn, kind: pytest.fail("the plant was picked")
    monkeypatch.setattr(skills, "go_to", lambda session, ref: {"outcome": "arrived", "steps": 1, "frames": 1})
    monkeypatch.setattr(skills, "_target_ref", lambda obs: "00000B02")
    # Nothing near enough to stop the walk, but near enough to arrive while she picks.
    monkeypatch.setattr(skills, "_hostiles", lambda obs, reach: [{"dist": 562}] if reach >= 562 else [])
    assert gather.gather(s)["outcome"] == "hostile_near"


def test_a_sweep_ends_when_the_plants_are_out_of_reach(monkeypatch):
    # life_01_007: six plants behind a garden wall in Leyawiin, six seconds of climbing each.
    plants = [{"ref": f"00000B0{n}", "base": "0000F001", "ft": FLOR, "pos": [100.0 * n, 0.0, 0.0]}
              for n in range(1, 7)]
    s = SimpleNamespace(seq=1, cur={"mode": 1, "pos": [0, 0, 0], "hp": 100, "nearby": plants},
                        magic=SimpleNamespace(harvests={"0000F001": ("000A7924", "Aloe Vera")}))
    monkeypatch.setattr(skills, "go_to", lambda session, ref: {"outcome": "stuck", "steps": 9, "frames": 370})
    monkeypatch.setattr(skills, "_hostiles", lambda obs, reach: [])
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: None)
    assert [gather.gather(s)["plants_visited"] for _ in range(3)] == [2, 0, 0]  # behind the same wall


@pytest.mark.parametrize("interruption", ["walk", "before_pick", "stuck"])
def test_a_plant_can_be_retried_after_a_fight_but_not_a_failed_walk(monkeypatch, interruption):
    ref = "00000B02"
    plant = {"ref": ref, "base": "0000F001", "ft": FLOR, "pos": [100.0, 0.0, 0.0]}
    s = SimpleNamespace(seq=1, cur={"mode": 1, "pos": [0, 0, 0], "hp": 100, "nearby": [plant]},
                        magic=SimpleNamespace(harvests={"0000F001": ("000A7924", "Aloe Vera")}))
    walks, activations = [], []

    def walk(session, target):
        walks.append(target)
        if len(walks) == 1 and interruption != "before_pick":
            return {"outcome": "hostile_near" if interruption == "walk" else "stuck"}
        session.cur["target"] = {"ref": target}
        return {"outcome": "arrived"}

    monkeypatch.setattr(skills, "go_to", walk)
    monkeypatch.setattr(skills, "_hostiles", lambda obs, reach: (
        [plant] if interruption == "before_pick" and len(walks) == 1 and reach == gather.PICK_CLEAR else []))
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: None)
    s.step = lambda turn, kind: activations.append(kind) or s.cur
    first = gather.gather(s)
    assert not activations
    if interruption == "stuck":
        assert first["outcome"] == "none_left"
        assert gather.gather(s)["outcome"] == "no_plants" and walks == [ref]
        return
    assert first["outcome"] == "hostile_near"
    assert gather.gather(s)["outcome"] == "none_left"
    assert walks == [ref, ref] and activations == ["gather_activate", "gather_wait"]
    assert gather.gather(s)["outcome"] == "no_plants"  # an empty harvest still counts


@pytest.mark.parametrize(("ready", "rank", "expect"), [
    (True, 24, "Aloe"), (True, 25, "Aloe"), (True, 49, "Aloe"),
    (True, 50, "Lavender"), (True, 75, "Lavender"), (False, 25, "Lavender"),
])
def test_preparing_walks_to_known_healing_plants_once_aloe_is_usable(ready, rank, expect):
    # An attractive patch of third-effect plants should not displace the usable one (nat_01_zi map).
    from vibqa.play import world as W

    cells = {1: W._Cell("", 60, (0, 0)), 2: W._Cell("", 60, (2, 0)), 3: W._Cell("", 60, (7, 0))}
    plants = [("Aloe", 2, 7), ("Lady's Mantle", 1, 7), ("Lavender", 3, 2), ("Fly Amanita", 3, 2)]
    ingredients, records = {}, []
    for i, (plant, slot, gx) in enumerate(plants):
        heal = {"effect": "Restore Health", "hostile": False, "detrimental": False}
        effects = [{"effect": "Other"}] * (slot - 1) + [heal]
        ingredients[str(i)] = (plant, effects, [plant])
        records.append(W._Record(100 + i, 2 if gx == 2 else 3, "FLOR", plant, (gx * 4096, 2048, 0)))
    s = SimpleNamespace(world=W.World(cells, {60: "Tamriel"}, records),
                        cur={"cell_id": "00000001", "pos": [2048, 2048, 0]},
                        magic=SimpleNamespace(ingredients=ingredients), goal={"success": {"ready": ready}},
                        saved_stats={"skills": {"Alchemy": rank}})
    ground = gather._next_ground(s)
    assert expect in ground["plants"]
    assert "Gather again" in ground["hint"]


@pytest.mark.parametrize(("met", "mates", "expect"), [
    (True, {"Foxglove": "Bugloss"}, "Foxglove"), (True, {}, "Aloe"), (False, {"Foxglove": "Bugloss"}, "Aloe"),
    (True, {"Moon Sugar": "Bugloss"}, "Aloe"),  # grows nowhere
])
def test_with_her_potions_brewed_she_gathers_what_goes_with_her_piles(monkeypatch, met, mates, expect):
    from vibqa.play import world as W

    cells = {1: W._Cell("", 60, (0, 0)), 2: W._Cell("", 60, (2, 0)), 3: W._Cell("", 60, (9, 0))}
    heal = {"effect": "Restore Health", "hostile": False, "detrimental": False}
    ingredients = {"0": ("Aloe", [heal], ["Aloe"]), "1": ("Lady's Mantle", [heal], ["Lady's Mantle"]),
                   "2": ("Foxglove", [{**heal, "effect": "Night-Eye"}], ["Foxglove"])}
    records = [W._Record(100 + i, 3 if name == "Foxglove" else 2, "FLOR", name, (x, 2048, 0))
               for i, (name, x) in enumerate((("Aloe", 9000), ("Lady's Mantle", 9000), ("Foxglove", 37000)))]
    s = SimpleNamespace(world=W.World(cells, {60: "Tamriel"}, records),
                        saved_stats={"skills": {"Alchemy": 39}},
                        cur={"cell_id": "00000001", "pos": [2048, 2048, 0]},
                        magic=SimpleNamespace(ingredients=ingredients), goal={"success": {"ready": True}})
    monkeypatch.setattr(gather.preparation, "potions_met", lambda session: met)
    monkeypatch.setattr(gather.preparation, "mates", lambda session: mates)
    assert expect in gather._next_ground(s)["plants"]


def test_a_plant_is_known_by_what_it_yields_too(monkeypatch):
    """life_01_016 asked for Aloe Vera Leaves, and the plant is called Aloe Vera."""
    plants = [{"ref": f"00000B0{n}", "base": f"0000F00{n}", "ft": FLOR, "pos": [100.0 * n, 0.0, 0.0]}
              for n in (1, 2)]
    s = SimpleNamespace(seq=1, cur={"mode": 1, "pos": [0, 0, 0], "hp": 100, "nearby": plants},
                        magic=SimpleNamespace(
                            harvests={"0000F001": ("1", "Lavender"), "0000F002": ("2", "Aloe Vera")},
                            ingredients={"1": ("Lavender Sprig", [], []), "2": ("Aloe Vera Leaves", [], [])}))
    monkeypatch.setattr(skills, "go_to", lambda session, ref: {"outcome": "stuck", "frames": 1})
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: None)
    assert [row["plant"] for row in gather.gather(s, "Aloe Vera Leaves")["visited"]] == ["Aloe Vera"]


def test_a_far_ground_is_reached_by_the_map_and_then_the_nearest_is_chosen(monkeypatch):
    far = {"near": "Near Varus Camp", "cell": "00000002", "pos": [130000, 0, 0], "dist": 130000, "plants": {}}
    near = {"near": "Near Garlas Agea", "cell": "00000002", "pos": [9000, 0, 0], "dist": 9000, "plants": {}}
    s = SimpleNamespace(seq=1, cur={"mode": 1, "pos": [0, 0, 0], "nearby": [], "cell_id": "00000002"},
                        magic=SimpleNamespace(harvests={}, ingredients={}),
                        world=SimpleNamespace(same_space=lambda a, b: True))
    grounds = [far, near, near]
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: grounds.pop(0))
    monkeypatch.setattr(gather.preparation, "by_map", lambda session, hit: hit["pos"] == far["pos"])
    monkeypatch.setattr(gather.world_map, "travel", lambda session, name, to, saves: {
        "outcome": "travelled", "place": "Anvil Main Gate", "steps": 4, "frames": 90})
    walks = []
    monkeypatch.setattr(skills, "travel", lambda session, pos: walks.append(pos) or session.cur.update(
        pos=pos) or {"outcome": "arrived", "steps": 2, "frames": 30})
    out = gather.gather(s)
    assert walks == [[9000.0, 0.0, 0.0]] and out["walked_to_ground"]["near"] == "Near Garlas Agea"
    assert out["took_the_map_to"] == "Anvil Main Gate"


def test_the_ground_the_map_took_her_to_is_not_taken_for_one_already_picked(monkeypatch):
    # AI-477: the map took shara_after_060 to Water's Edge. The lettuce grew 1,000 units from there, and what
    # lies that near is left out as just picked. The next one was 274,347 units away.
    water, far = ({"near": near, "cell": "00000002", "pos": [x, 0, 0], "dist": dist, "plants": {"Lettuce": 4}}
                  for near, x, dist in (
                      ("Near Water's Edge", 131000, 1000), ("Near Applewatch", 405000, 274000)))
    lettuce = {"ref": "00000C01", "base": "0000F001", "ft": FLOR, "pos": [131000.0, 0.0, 0.0]}
    s = SimpleNamespace(seq=1, cur={"mode": 1, "pos": [0, 0, 0], "nearby": [], "cell_id": "00000002",
                                    "hp": 100, "possessions": {"items": []}},
                        gather_ground=water, gather_wish="lettuce",
                        magic=SimpleNamespace(harvests={"0000F001": ("000A7924", "Lettuce")}, ingredients={}),
                        world=SimpleNamespace(same_space=lambda a, b: True))
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: far)
    monkeypatch.setattr(gather.preparation, "by_map", lambda session, hit: session.cur["pos"][0] == 0)
    monkeypatch.setattr(gather.world_map, "travel", lambda session, name, to, saves: session.cur.update(
        pos=[130000, 0, 0], nearby=[lettuce]) or {"outcome": "travelled", "place": "Water's Edge"})
    monkeypatch.setattr(skills, "travel", lambda session, pos: {"outcome": "stuck"})
    monkeypatch.setattr(skills, "go_to", lambda session, ref: {"outcome": "timeout"})
    out = gather.gather(s, "Lettuce")
    assert out["took_the_map_to"] == "Water's Edge" and out["walked_to_ground"]["near"] == "Near Water's Edge"
    assert [row["plant"] for row in out["visited"]] == ["Lettuce"]


def test_the_ground_of_an_earlier_wish_is_forgotten(monkeypatch):
    # batch1_knight_136 had asked for Mandrake in Chorrol. In the Gold Coast "gather" took her back (AI-954).
    far, near = ({"near": name, "pos": [x, 0, 0], "dist": x, "plants": {plant: 9}} for name, x, plant in (
        ("Near Hackdirt", 90000, "Mandrake Root"), ("Near Camp Ales", 5000, "Lady's Mantle Leaves")))
    s = SimpleNamespace(seq=1, cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 100, "nearby": [],
                                    "possessions": {"items": []}}, gather_ground=far,
                        gather_wish="mandrake root", magic=SimpleNamespace(harvests={}, ingredients={}))
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: near)
    monkeypatch.setattr(skills, "travel", lambda session, pos, door=None: {"outcome": "menu_opened"})
    assert gather.gather(s)["walked_to_ground"]["near"] == "Near Camp Ales"
    assert gather.gather(s)["walked_to_ground"]["near"] == "Near Camp Ales" and s.gather_ground is near


def test_plants_beyond_a_door_are_told_as_such(monkeypatch):
    ground = {"near": "Near Fort Wariel", "cell": "00000002", "pos": [9000, 0, 0], "dist": 9000, "plants": {}}
    s = SimpleNamespace(seq=1, cur={"mode": 1, "pos": [0, 0, 0], "nearby": [], "cell_id": "00000001"},
                        magic=SimpleNamespace(harvests={}, ingredients={}),
                        world=SimpleNamespace(same_space=lambda a, b: a == b))
    monkeypatch.setattr(gather, "_next_ground", lambda session, only=None: ground)
    monkeypatch.setattr(gather.preparation, "by_map", lambda session, hit: False)
    monkeypatch.setattr(skills, "travel", lambda *a: pytest.fail("walked at a wall"))
    out = gather.gather(s)
    assert out["outcome"] == gather.OUTSIDE and "Near Fort Wariel" in out["hint"]
    assert s.gather_ground is ground


@pytest.mark.parametrize("grid, tried", [(None, ["101", "103"]), (object(), ["101", "102", "103"])])
def test_what_stands_behind_the_same_wall_is_left_alone(monkeypatch, grid, tried):
    """Haskill's room stands in the open land, with the plants of that land around it (AI-893). There the map
    has no paths. Where it has some, only what stands beside the plant is behind the same thing."""
    def plant(ref, x, y):
        return {"ref": ref, "base": "0x00000001", "type": "FLOR", "ft": 31, "pos": [x, y, 0.0],
                "dist": 999.0}

    plants = [plant("101", 180.0, 0.0), plant("104", 190.0, 100.0), plant("102", 1800.0, 500.0),
              plant("103", 0.0, 1900.0)]
    monkeypatch.setattr(gather.P, "nearby_raw", lambda obs: plants)
    s = SimpleNamespace(
        cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "cell_id": "0x00019A52", "possessions": {}},
        magic=SimpleNamespace(harvests={"0x00000001": ("00000002", "Withering Moon")}, ingredients={}),
        nav=SimpleNamespace(for_cell=lambda cell: grid), goal={}, weights={})
    walks = []

    def go_to(session, ref):
        assert ui_memory(session).light_walk
        walks.append(ref.lstrip("0"))
        return {"outcome": "stuck", "steps": 1, "frames": 9}

    monkeypatch.setattr(gather.skills, "go_to", go_to)
    monkeypatch.setattr(gather.hazards, "trapped", lambda *a: set())
    monkeypatch.setattr(gather, "_next_ground", lambda *a: None)
    gather._sweep(s)
    assert walks == tried and not ui_memory(s).light_walk
    gather._sweep(s)  # asked again: nothing new to try
    assert walks == tried


def test_saturated_potions_skip_common_flora_in_zero_frames_and_never_eject_cave(monkeypatch):
    # AI-1087: Urzara held 163 potions inside Swampy Cave; gather must not sweep common fungi or return
    # ground_outside, while still picking active quest flora (e.g. Nirnroot) if loaded nearby.
    wisp = {"ref": "00000B01", "base": "0000F001", "ft": FLOR, "pos": [200.0, 0.0, 0.0]}
    nirn = {"ref": "00000B02", "base": "0000F002", "ft": FLOR, "pos": [300.0, 0.0, 0.0]}
    s = SimpleNamespace(
        seq=1, opt=SimpleNamespace(goal="own_life"),
        cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 435, "cell_id": "0000BE59", "cflags": 1,
             "nearby": [wisp, nirn], "possessions": {"items": [{"id": "FF000001", "ft": 40, "count": 163}],
                                                     "items_complete": True}},
        magic=SimpleNamespace(
            harvests={"0000F001": ("0001", "Wisp Stalks"), "0000F002": ("0002", "Nirnroot Plant")},
            ingredients={"0001": ("Wisp Stalk Caps", [], ["Wisp Stalks"]),
                         "0002": ("Nirnroot", [], ["Nirnroot Plant"])},
            describe=lambda fid: {"name": "Restore Health", "kind": "potion", "effects": [
                {"effect": "Restore Health", "code": "REHE", "range": "self",
                 "magnitude": 16, "duration": 10, "hostile": False, "detrimental": False}]}),
        world=SimpleNamespace(same_space=lambda a, b: a == b, region=lambda _c: ""))
    monkeypatch.setattr(gather.preparation, "mind_short", lambda session: False)
    monkeypatch.setattr(gather.errands, "things", lambda session: set())
    monkeypatch.setattr(gather, "_next_ground", lambda *a: {"near": "Near Bawn", "cell": "000033CD",
                                                            "pos": [9000, 0, 0], "dist": 9000, "plants": {}})
    out = gather.gather(s)
    assert out["outcome"] == "no_plants" and out["frames"] == 0 and out["plants_visited"] == 0
    assert "plenty of healing potions" in out["hint"]
    assert not wayside.plants(s, s.cur)

    # When an active quest seeks Nirnroot, saturated gather & wayside still pick Nirnroot only.
    walked = []
    monkeypatch.setattr(gather.errands, "things", lambda session: {"Nirnroot"})
    monkeypatch.setattr(skills, "go_to", lambda session, ref: walked.append(ref) or {"outcome": "timeout"})
    assert [r["ref"] for r in wayside.plants(s, s.cur)] == ["00000B02"]
    out2 = gather.gather(s)
    assert walked == ["00000B02"] and out2["outcome"] != gather.OUTSIDE
    # None left around her: batch1_knight_216 was told to leave foraging alone, and lacked 25 of them.
    s.cur["nearby"] = [wisp]
    hint = gather.gather(s)["hint"]
    assert 'the query "Nirnroot"' in hint and "plenty" not in hint


def test_own_life_and_dungeon_gather_stay_local_and_cap_overland_trips(monkeypatch):
    # AI-1087: unparameterized gather in own_life or inside a non-city dungeon never emits ground_outside.
    outside = {"near": "Near Bawn", "cell": "000033CD", "pos": [9000, 0, 0], "dist": 9000, "plants": {}}
    s = SimpleNamespace(
        seq=1, opt=SimpleNamespace(goal="own_life"),
        cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 200, "cell_id": "0000BE59", "cflags": 1,
             "nearby": [], "possessions": {"items": [], "items_complete": True}},
        magic=SimpleNamespace(harvests={}, ingredients={}, describe=lambda _f: {}),
        world=SimpleNamespace(same_space=lambda a, b: a == b, region=lambda _c: ""))
    monkeypatch.setattr(gather, "_next_ground", lambda *a: outside)
    monkeypatch.setattr(gather.preparation, "mind_short", lambda session: False)
    assert gather.gather(s)["outcome"] == "no_plants" and s.gather_ground is None

    # In prepare_kvatch inside a cave (in_city is False), gather also refuses ground_outside ejection.
    s.opt.goal = "prepare_kvatch"
    assert gather.gather(s)["outcome"] == "no_plants" and s.gather_ground is None

    # Outdoors in prepare_kvatch, consecutive overland trips stop at GATHER_TRIP_CAP.
    s.cur["cflags"] = 0
    s.cur["cell_id"] = "000033CD"
    monkeypatch.setattr(skills, "travel", lambda session, pos: session.cur.update(pos=pos) or {
        "outcome": "arrived", "steps": 1, "frames": 10})
    for _ in range(gather.GATHER_TRIP_CAP):
        res = gather.gather(s)
        assert "walked_to_ground" in res
        s.cur["pos"] = [0.0, 0.0, 0.0]
    capped = gather.gather(s)
    assert "walked_to_ground" not in capped and "several gathering trips" in capped["hint"]
