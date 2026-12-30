"""Parity and fast-path tests for Records.called, loot.places ownership filter, and wayside.spot."""

from __future__ import annotations

from types import SimpleNamespace

from vibqa.play import apparel, footing, hazards, loot, wayside
from vibqa.play.ui import holdings


def test_records_called_cached_matches_dict_merge_and_deduplication():
    sword_a = apparel.Weapon("Shared Blade", "Blade", False, 10, 1.0, 100, 12, False)
    sword_b = apparel.Weapon("Shared Blade", "Blade", False, 14, 1.0, 150, 16, False)
    boots = apparel.Piece("Steel Boots", 1 << 5, 5.0, 10.0, False, True)
    catalog = apparel.Catalog(
        by_id={"00000010": boots, "00000020": sword_a},
        weapons={"00000020": sword_b, "00000021": sword_a, "00000022": sword_a, "00000023": sword_b},
    )
    sess = SimpleNamespace(apparel=catalog, commerce={}, cfg=None)
    holdings._GEAR_BY_NAME.clear()
    try:
        records = holdings.Records(sess)
        first = records.called("shared blade")
        second = records.called("SHARED BLADE")
        # by_id overrides weapons for 00000020 (sword_a), deduplicating 00000021/00000022.
        assert [r.form_id for r in first] == ["00000020", "00000023"]
        assert [r.form_id for r in second] == ["00000020", "00000023"]
        assert [r.name for r in records.called("steel boots")] == ["Steel Boots"]
        assert records.called("nonexistent item") == []
    finally:
        holdings._GEAR_BY_NAME.clear()


def test_loot_places_skips_pack_build_for_owned_containers(monkeypatch):
    pack_calls = 0
    real_pack = loot._Pack

    def counted_pack(session):
        nonlocal pack_calls
        pack_calls += 1
        return real_pack(session)

    monkeypatch.setattr(loot, "_Pack", counted_pack)
    monkeypatch.setattr(loot, "someone_elses", lambda _s, ref: ref == "00000100")

    barrel = {
        "ref": "0x00000100", "base": "0x000000C2", "ft": 23, "pos": [100.0, 0.0, 0.0],
        "dist": 100.0, "dead": 0, "hostile": 0, "destroyed": 0,
    }
    sess = SimpleNamespace(
        cur={
            "mode": 1, "cell_id": "0x0001BD1E", "pos": [0.0, 0.0, 0.0], "yaw": 0.0,
            "nearby": [barrel],
            "possessions": {
                "items": [], "items_complete": True, "carry_weight": 0.0, "carry_capacity": 200.0,
            },
        },
        _stash={},
        world=SimpleNamespace(region=lambda _cell: "Wilderness"),
        holders={"000000C2": {"0000000F"}},
        name_of=lambda _ref, _base: "Barrel",
        magic=None,
        apparel=None,
        saved_stats={},
        goal={"alignment": "lawful"},
    )
    monkeypatch.setattr(loot.alignment, "of", lambda _s: SimpleNamespace(for_gain=False))
    assert loot.places(sess, reach=wayside.ASIDE) == []
    assert pack_calls == 0

    # When stealing is allowed and she is alone, the owned container is evaluated normally.
    monkeypatch.setattr(loot.alignment, "of", lambda _s: SimpleNamespace(for_gain=True))
    found = loot.places(sess, reach=wayside.ASIDE)
    assert [r["ref"] for r in found] == ["00000100"]
    assert pack_calls == 1


def test_wayside_spot_passes_aside_reach(monkeypatch):
    seen_reach: list[float] = []

    def fake_places(_session, _ref=None, obs=None, *, reach=loot.REACH):
        assert obs is sess.cur
        seen_reach.append(reach)
        return []

    monkeypatch.setattr(loot, "places", fake_places)
    monkeypatch.setattr(wayside, "plants", lambda *_a, **_k: [])
    monkeypatch.setattr(wayside.breath, "beside", lambda *_: None)

    sess = SimpleNamespace(cur={"pos": [0.0, 0.0, 0.0], "yaw_deg": 0.0, "rot": [0.0, 0.0, 0.0], "body": {}})
    assert wayside.spot(sess, sess.cur, set()) is None
    assert seen_reach == [wayside.ASIDE]


def test_wayside_plants_reach_filters_before_hazards_trapped(monkeypatch):
    seen_rows: list[list[str]] = []
    seen_plant_reach: list[float] = []

    def fake_trapped(_session, _obs, rows):
        seen_rows.append([r["ref"] for r in rows])
        return set()

    monkeypatch.setattr(hazards, "trapped", fake_trapped)
    monkeypatch.setattr(wayside.belongings, "full", lambda *_a, **_k: False)
    monkeypatch.setattr(wayside.belongings, "_ingredient_counts", lambda _p: {})
    monkeypatch.setattr(wayside.preparation, "useful_ingredients", lambda _s: {"Aloe Vera Leaves"})

    obs = {
        "pos": [0.0, 0.0, 0.0],
        "yaw_deg": 0.0,
        "rot": [0.0, 0.0, 0.0],
        "body": {},
        "possessions": {"items": [], "carry_weight": 0.0, "carry_capacity": 200.0},
        "nearby": [
            {"ref": "0x00000B01", "base": "0x0000F001", "ft": 31, "pos": [200.0, 0.0, 0.0], "dist": 200.0},
            {"ref": "0x00000B02", "base": "0x0000F001", "ft": 31, "pos": [900.0, 0.0, 0.0], "dist": 900.0},
        ],
    }
    sess = SimpleNamespace(
        cur=obs,
        magic=SimpleNamespace(
            harvests={"0000F001": ("000A7924", "Aloe Vera")},
            ingredients={"000A7924": ("Aloe Vera Leaves", [], [])},
        ),
        weights={},
    )
    near_only = wayside.plants(sess, obs, reach=wayside.ASIDE)
    all_plants = wayside.plants(sess, obs)
    assert [r["ref"] for r in near_only] == ["00000B01"]
    assert [r["ref"] for r in all_plants] == ["00000B01", "00000B02"]
    assert seen_rows == [["00000B01"], ["00000B01", "00000B02"]]

    real_plants = wayside.plants

    def spy_plants(_session, _obs, *, reach=float("inf")):
        seen_plant_reach.append(reach)
        return real_plants(_session, _obs, reach=reach)

    monkeypatch.setattr(loot, "places", lambda *_a, **_k: [])
    monkeypatch.setattr(wayside, "plants", spy_plants)
    monkeypatch.setattr(wayside.breath, "beside", lambda *_a, **_k: None)
    monkeypatch.setattr(wayside.skills, "shut_door_between", lambda *_a, **_k: None)
    monkeypatch.setattr(wayside, "footing", lambda *_a, **_k: False)
    monkeypatch.setattr(hazards, "nearby", lambda *_a, **_k: [])
    assert wayside.spot(sess, obs, set()) is None
    assert seen_plant_reach == [wayside.ASIDE]


def test_hazards_trapped_caches_by_connected_component_and_shares_surfaces(monkeypatch):
    zone_row = {
        "ref": "00001001", "base": "00002001", "type": "ACTI",
        "name": "Trigger", "effect": "impact",
        "zone": [[500.0, 0.0, 0.0], [50.0, 200.0, 200.0], 0.0, True],
    }
    pts = [(0.0, 0.0, 0.0), (300.0, 0.0, 0.0)]
    adj = [[1], [0]]

    class FakeGrid:
        def __init__(self):
            self.pts = pts
            self.adj = adj

        def near(self, x, y, r):
            return sorted(
                (((p[0] - x) ** 2 + (p[1] - y) ** 2) ** 0.5, i)
                for i, p in enumerate(pts)
                if ((p[0] - x) ** 2 + (p[1] - y) ** 2) ** 0.5 <= r
            )

        def through(self, _zone):
            return set()

    surface_calls: list[tuple[list[float], float]] = []

    class FakeSurfaces:
        def ways(self, start, ends, _most, fall=None, leaps=False):
            # Item at x=800 crosses x=500 trap; item at x=700 returns free via detour at y=400.
            assert ends
            if start[0] >= 750.0:
                return {0: (500.0, [(start, False), ([300.0, 0.0, 0.0], False)])}
            return {
                0: (
                    500.0,
                    [
                        (start, False),
                        ([start[0], 400.0, 0.0], False),
                        ([300.0, 400.0, 0.0], False),
                        ([300.0, 0.0, 0.0], False),
                    ],
                )
            }

    def fake_surfaces(_session, obs, reach, keep=True):
        assert keep is False
        surface_calls.append((list(obs["pos"]), reach))
        return FakeSurfaces()

    grid = FakeGrid()
    monkeypatch.setattr(footing, "_surfaces", fake_surfaces)
    monkeypatch.setattr(
        "vibqa.play.skills.nav_for",
        lambda _s, _obs: grid,
    )
    sess = SimpleNamespace(
        world=SimpleNamespace(hazards={"00001001": zone_row}),
        new_game=True,
    )
    items = [
        {"ref": "00000C01", "pos": [800.0, 0.0, 0.0]},
        {"ref": "00000C02", "pos": [700.0, 50.0, 0.0]},  # 112u from C01 -> shares Surfaces
    ]
    trap_obj = {"ref": "0x00001001", "base": "0x00002001", "ft": 18, "pos": [500.0, 0.0, 0.0]}
    obs1 = {"mode": 1, "cell_id": "0x00019334", "cflags": 1, "pos": [0.0, 0.0, 0.0], "nearby": [trap_obj]}
    obs2 = {"mode": 1, "cell_id": "0x00019334", "cflags": 1, "pos": [300.0, 0.0, 0.0], "nearby": [trap_obj]}

    assert hazards.trapped(sess, obs1, items) == {"00000C01"}
    assert len(surface_calls) == 1
    assert surface_calls[0][1] == hazards.DEAD_END + hazards.CLUSTER_PAD

    # Moving to node 1 in the same connected component must reuse the cache with zero _surfaces calls.
    assert hazards.trapped(sess, obs2, items) == {"00000C01"}
    assert len(surface_calls) == 1
