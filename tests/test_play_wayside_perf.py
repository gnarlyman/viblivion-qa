"""Parity and fast-path performance tests for wayside, loot caches, video tap, and chapters."""

from __future__ import annotations

import ctypes
import io
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from vibqa.live.frames import (
    BGRA_FORMATS,
    CONTROL_SIZE,
    DATA_GEN,
    MAGIC,
    PIXEL_OFFSET,
    PUBLISHED,
    RGBA_FORMATS,
    SLOT_COUNT,
    SLOT_STRIDE,
    VERSION,
    WANT_FPS,
    WANT_MAX_HEIGHT,
    WANT_UNTIL,
)
from vibqa.play import apparel, footing, hazards, loot, wayside
from vibqa.play.ipc.video import TurnVideo
from vibqa.play.soak.chapters import ChapterWriter, metadata
from vibqa.play.state import ItemCatalog, ItemRecord
from vibqa.play.ui import holdings
from vibqa.rt_play.shm_bridge import LiveVideoTap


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


def test_wayside_spot_geometric_prefilter_skips_or_scopes_loot_places(monkeypatch):
    seen_calls: list[tuple[float, set[str] | None]] = []

    def fake_places(_session, _ref=None, obs=None, *, reach=loot.REACH, only_refs=None):
        seen_calls.append((reach, set(only_refs) if only_refs is not None else None))
        return []

    monkeypatch.setattr(loot, "places", fake_places)
    monkeypatch.setattr(wayside, "plants", lambda *_a, **_k: [])
    monkeypatch.setattr(wayside.breath, "beside", lambda *_: None)

    # 1) Spiral ramp container at dz=350 (> loot.FLOOR) + tried container -> skips loot.places!
    obs = {
        "cell_id": "0x00019334",
        "pos": [0.0, 0.0, 0.0],
        "yaw_deg": 0.0,
        "rot": [0.0, 0.0, 0.0],
        "body": {},
        "nearby": [
            {"ref": "0x00000A01", "base": "0x000000C2", "ft": 23, "pos": [120.0, 0.0, 350.0], "dist": 370.0},
            {"ref": "0x00000A02", "base": "0x000000C2", "ft": 23, "pos": [100.0, 0.0, 0.0], "dist": 100.0},
        ],
    }
    sess = SimpleNamespace(cur=obs, _stash={})
    assert wayside.spot(sess, obs, {"00000A02"}) is None
    assert seen_calls == []

    # 2) Valid same-floor container passes reach=ASIDE and exact only_refs={"00000A02"}!
    assert wayside.spot(sess, obs, set()) is None
    assert seen_calls == [(wayside.ASIDE, {"00000A02"})]

    # 3) Lightweight throttle: < 160 units moved in same cell: nothing is run again
    obs["pos"] = [20.0, 0.0, 0.0]
    assert wayside.spot(sess, obs, set()) is None
    assert len(seen_calls) == 1

    # Moving >= 160 units re-probes
    obs["pos"] = [80.0, 0.0, 0.0]
    assert wayside.spot(sess, obs, set()) is None
    assert len(seen_calls) == 1
    obs["pos"] = [165.0, 0.0, 0.0]
    assert wayside.spot(sess, obs, set()) is None
    assert len(seen_calls) == 2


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
        _stash={},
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
        {"ref": "00000C02", "pos": [700.0, 50.0, 0.0]},
    ]
    trap_obj = {"ref": "0x00001001", "base": "0x00002001", "ft": 18, "pos": [500.0, 0.0, 0.0]}
    obs1 = {"mode": 1, "cell_id": "0x00019334", "cflags": 1, "pos": [0.0, 0.0, 0.0], "nearby": [trap_obj]}
    obs2 = {"mode": 1, "cell_id": "0x00019334", "cflags": 1, "pos": [300.0, 0.0, 0.0], "nearby": [trap_obj]}

    assert hazards.trapped(sess, obs1, items) == {"00000C01"}
    assert len(surface_calls) == 1
    assert surface_calls[0][1] == hazards.DEAD_END + hazards.CLUSTER_PAD

    assert hazards.trapped(sess, obs2, items) == {"00000C01"}
    assert len(surface_calls) == 1


def test_is_book_o1_frozenset_cache_works_on_frozen_item_catalog_and_namespace():
    loot._CATALOG_BOOK_NAMES.clear()
    records = {
        f"{i:08X}": ItemRecord(
            f"{i:08X}",
            f"Tome {i}" if i % 25 == 0 else f"Clutter {i}",
            "BOOK" if i % 25 == 0 else "MISC",
            kind="book" if i % 25 == 0 else "misc",
        )
        for i in range(1, 2001)
    }
    frozen_cat = ItemCatalog(records)
    ns_cat = SimpleNamespace(records=records)
    sess = SimpleNamespace(books={})

    for cat in (frozen_cat, ns_cat):
        pack = SimpleNamespace(held=SimpleNamespace(records=SimpleNamespace(game=cat)))
        assert loot._is_book(sess, "tome 50", pack) is True
        assert loot._is_book(sess, "Clutter 51", pack) is False
    assert isinstance(ns_cat._book_names_cf, frozenset)
    assert "tome 50" in ns_cat._book_names_cf

    pack_frozen = SimpleNamespace(held=SimpleNamespace(records=SimpleNamespace(game=frozen_cat)))
    t0 = time.perf_counter()
    for _ in range(2000):
        assert loot._is_book(sess, "Clutter 51", pack_frozen) is False
    dt_ms = (time.perf_counter() - t0) * 1000.0
    assert dt_ms < 25.0, f"_is_book 2000 lookups took {dt_ms:.2f} ms"


def test_can_hold_cache_reuse_invalidation_and_1721_item_wayside_benchmark(monkeypatch):
    loot._CATALOG_BOOK_NAMES.clear()
    holdings._GEAR_BY_NAME.clear()

    # Build a synthetic 1,721-item leveled container ("Fleshy Pod") + 7,058-record catalog
    n_container = 1721
    weapons = {}
    armor = {}
    names = {}
    weights = {}
    cat_records = {}
    holder_fids = set()

    for i in range(1, n_container + 1):
        fid = f"{0x010000 + i:08X}"
        holder_fids.add(fid)
        if i % 3 == 0:
            wname = f"Iron Sword {i}"
            weapons[fid] = apparel.Weapon(wname, "Blade", False, 6, 12.0, 40, 8, False)
            names[fid] = wname
            weights[fid] = 12.0
            cat_records[fid] = ItemRecord(fid, wname, "WEAP", 12.0, 40, 8.0, "weapon", "Blade", kind="weapon")
        elif i % 3 == 1:
            aname = f"Fur Cuirass {i}"
            armor[fid] = apparel.Piece(aname, 1 << 2, 18.0, 4.0, False, False)
            names[fid] = aname
            weights[fid] = 18.0
            cat_records[fid] = ItemRecord(
                fid, aname, "ARMO", 18.0, 35, 4.0, "torso", "Light Armor", kind="armor"
            )
        else:
            mname = f"Bone Shard {i}"
            names[fid] = mname
            weights[fid] = 3.0
            cat_records[fid] = ItemRecord(fid, mname, "MISC", 3.0, 2, kind="misc")

    for b in range(n_container + 1, 7059):
        fid = f"{0x020000 + b:08X}"
        bname = f"Chronicle {b}" if b % 10 == 0 else f"Plate {b}"
        ftype = "BOOK" if b % 10 == 0 else "MISC"
        cat_records[fid] = ItemRecord(fid, bname, ftype, 1.0, 5, kind="book" if ftype == "BOOK" else "misc")

    # Add a superior Daedric blade & heavy cuirass in player's full pack (spare carry 8.0 < 20.0,
    # gold = 1500 >= GOLD_ENOUGH = 1000) so none of the 1,721 items are wanted!
    best_blade = "00090001"
    best_cuirass = "00090002"
    weapons[best_blade] = apparel.Weapon("Hero Longsword", "Blade", False, 24, 15.0, 800, 28, True)
    armor[best_cuirass] = apparel.Piece("Hero Cuirass", 1 << 2, 35.0, 22.0, False, True)
    names[best_blade] = "Hero Longsword"
    names[best_cuirass] = "Hero Cuirass"
    names["0000000F"] = "Gold"
    names["0000000C"] = "Repair Hammer"
    cat_records[best_blade] = ItemRecord(
        best_blade, "Hero Longsword", "WEAP", 15.0, 800, 28.0, "weapon", "Blade", kind="weapon"
    )
    cat_records[best_cuirass] = ItemRecord(
        best_cuirass, "Hero Cuirass", "ARMO", 35.0, 1200, 22.0, "torso", "Heavy Armor", kind="armor"
    )

    frozen_catalog = ItemCatalog(cat_records)
    by_name_map: dict[str, list[ItemRecord]] = {}
    for r in cat_records.values():
        if r.slot:
            by_name_map.setdefault(r.name.casefold(), []).append(r)
    by_name_tuples = {k: tuple(v) for k, v in by_name_map.items()}
    monkeypatch.setattr(holdings, "_official_for", lambda *_a: (frozen_catalog, by_name_tuples))

    pod = {
        "ref": "0x000F00D1",
        "base": "0x000C0FF1",
        "ft": 23,
        "pos": [160.0, 0.0, 0.0],
        "dist": 160.0,
        "dead": 0,
        "hostile": 0,
        "destroyed": 0,
    }
    carried_items = [
        {"id": "0x0000000F", "ft": 25, "count": 1500, "equipped": False},
        {"id": "0x0000000C", "ft": 25, "count": 25, "equipped": False},
        {"id": f"0x{best_blade}", "ft": 33, "count": 1, "equipped": True, "health": 100},
        {"id": f"0x{best_cuirass}", "ft": 20, "count": 1, "equipped": True, "health": 100},
    ]
    for s_idx in range(1, 46):
        fid = f"{0x010000 + s_idx * 3:08X}"
        carried_items.append({"id": f"0x{fid}", "ft": 33, "count": 1, "equipped": False, "health": 90})

    obs = {
        "mode": 1,
        "cell_id": "0x00019334",
        "cflags": 1,
        "pos": [0.0, 0.0, 0.0],
        "yaw_deg": 0.0,
        "rot": [0.0, 0.0, 0.0],
        "body": {},
        "nearby": [pod],
        "watch": {"i0000000F": 1500},
        "possessions": {
            "items_complete": True,
            "carry_weight": 192.0,
            "carry_capacity": 200.0,
            "items": carried_items,
        },
    }
    sess = SimpleNamespace(
        cur=obs,
        _stash={},
        _can_hold_cache={},
        _wayside_spot_cache={},
        world=SimpleNamespace(region=lambda _cell: "Oblivion"),
        holders={"000C0FF1": holder_fids | {"0000000F"}},
        weights=weights,
        name_of=lambda _ref, base: names.get(base),
        apparel=apparel.Catalog(by_id=armor, weapons=weapons),
        commerce={
            fid: {"base_value": rec.gold_value, "weight": rec.weight}
            for fid, rec in cat_records.items()
        },
        magic=None,
        books={},
        saved_stats={"skills": {"Blade": 60, "Heavy Armor": 60}},
        goal={"alignment": "lawful"},
        cfg=None,
        plugins=None,
    )

    may_hold_calls = 0
    real_may_hold = loot._may_hold

    def spy_may_hold(s, inside, pack):
        nonlocal may_hold_calls
        may_hold_calls += 1
        return real_may_hold(s, inside, pack)

    monkeypatch.setattr(loot, "_may_hold", spy_may_hold)

    # Verify cold uncached legacy scan (no _is_book cache, spare carry > 20) exceeds 100 ms
    real_is_book = loot._is_book

    def uncached_linear_is_book(_s, name, _pack):
        low = name.casefold()
        return any(
            r.form_type == "BOOK" and r.kind == "book" and r.name.casefold() == low
            for r in frozen_catalog.records.values()
        )

    obs["possessions"]["carry_weight"] = 100.0
    monkeypatch.setattr(loot, "_is_book", uncached_linear_is_book)
    sess._can_hold_cache.clear()
    t_legacy0 = time.perf_counter()
    assert loot.places(sess, obs=obs, reach=wayside.ASIDE) == []
    legacy_cold_ms = (time.perf_counter() - t_legacy0) * 1000.0
    monkeypatch.setattr(loot, "_is_book", real_is_book)
    obs["possessions"]["carry_weight"] = 192.0
    sess._can_hold_cache.clear()
    may_hold_calls = 0
    assert legacy_cold_ms > 100.0, f"Expected cold uncached > 100 ms, got {legacy_cold_ms:.2f} ms"

    # Cold pass evaluates _may_hold once and caches False in sess._can_hold_cache
    t_cold0 = time.perf_counter()
    assert wayside.spot(sess, obs, set()) is None
    cold_ms = (time.perf_counter() - t_cold0) * 1000.0
    assert may_hold_calls == 1
    assert sess._can_hold_cache["holds"]["000C0FF1"] is False

    # Warm pass after moving > 160 units (bypasses wayside throttle, hits _can_hold_cache in < 5 ms!)
    obs["pos"] = [0.0, 170.0, 0.0]
    pod["pos"] = [160.0, 170.0, 0.0]
    t_warm0 = time.perf_counter()
    assert wayside.spot(sess, obs, set()) is None
    warm_ms = (time.perf_counter() - t_warm0) * 1000.0
    assert may_hold_calls == 1
    assert warm_ms < 5.0, f"Warm wayside.spot took {warm_ms:.2f} ms (cold was {cold_ms:.2f} ms)"

    # H-538: 263 stacks, at a run past the same barrel. Her pack is gone through once, not at each look.
    built, pack_of = [], loot._Pack
    monkeypatch.setattr(loot, "_Pack", lambda s: built.append(1) or pack_of(s))
    carried_items += [{"id": f"0x{0x020001 + n_container + n:08X}", "ft": 27, "count": 1}
                      for n in range(263 - len(carried_items))]
    took = []
    for step in range(1, 13):
        obs["pos"] = [0.0, 170.0 + 80.0 * step, 0.0]
        pod["pos"] = [160.0, 170.0 + 80.0 * step, 0.0]
        t_step = time.perf_counter()
        assert wayside.spot(sess, obs, set()) is None
        took.append((time.perf_counter() - t_step) * 1000.0)
    assert len(built) == 1 and may_hold_calls == 2
    assert sorted(took)[-2] < 5.0, took  # the first look is the dear one
    sess.saved_stats = {"skills": {"Blade": 61, "Heavy Armor": 60}}  # what is worth it depends on her ranks
    obs["pos"] = [0.0, 1330.0, 0.0]
    pod["pos"] = [160.0, 1330.0, 0.0]
    assert wayside.spot(sess, obs, set()) is None and len(built) == 2

    # Cache invalidation: when gold drops below 1000 in the wild (_pays flips False -> True),
    # _can_hold_cache invalidates and container with gold becomes lootable!
    obs["watch"]["i0000000F"] = 100
    obs["possessions"]["items"][0]["count"] = 100
    assert [r["ref"] for r in loot.places(sess, obs=obs, reach=wayside.ASIDE)] == ["000F00D1"]
    assert may_hold_calls == 4


def test_turn_video_capture_nonblocking_coalesce_and_480p_downscale(tmp_path: Path):
    frames = tmp_path / "frames"
    frames.mkdir()
    tv = TurnVideo(capacity=4, max_pending=1)

    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (220, 40, 10)).save(buf, format="JPEG")
    jpeg_bytes = buf.getvalue()
    seen_poll_kwargs: list[dict] = []

    def fake_poll_jpeg(**kwargs):
        seen_poll_kwargs.append(kwargs)
        return SimpleNamespace(jpeg_bytes=jpeg_bytes)

    tv.tap = SimpleNamespace(poll_jpeg=fake_poll_jpeg, close=lambda: None)

    gate = threading.Event()
    started = threading.Event()

    def slow_encode(src_io: io.BytesIO, dst_path: Path) -> bool:
        started.set()
        gate.wait(timeout=5.0)
        dst_path.write_bytes(src_io.read())
        return True

    with ThreadPoolExecutor(1) as pool:
        assert tv.capture("t0000", frames, slow_encode, pool=pool) == "frames/t0000.png"
        assert seen_poll_kwargs[-1] == {"quality": 85, "max_model_height": 480}
        started.wait(timeout=2.0)

        # While first WebP encode is still running, second capture returns None immediately (< 15 ms)!
        t0 = time.perf_counter()
        assert tv.capture("t0001", frames, slow_encode, pool=pool) is None
        dt_ms = (time.perf_counter() - t0) * 1000.0
        assert dt_ms < 20.0

        # Release worker and reap on next capture
        gate.set()
        time.sleep(0.05)
        assert tv.capture("t0002", frames, slow_encode, pool=pool) == "frames/t0002.png"
    tv.finish(frames, crashed=False, to_png=lambda *_a: True)
    assert tv.saved == 2


def test_live_video_tap_poll_jpeg_bgrx_rgbx_channel_order_and_keep_alive_nondowngrade(monkeypatch):
    # Allocate in-memory ctypes control block and data slot to test LiveVideoTap without a game process
    w, h = 16, 12
    row_stride = w * 4 + 16  # include stride padding to test row_stride handling
    slot_stride = PIXEL_OFFSET + h * row_stride + 64

    ctl_buf = (ctypes.c_ubyte * CONTROL_SIZE)()
    data_buf = (ctypes.c_ubyte * (slot_stride * 2))()
    ctl_addr = ctypes.addressof(ctl_buf)
    data_addr = ctypes.addressof(data_buf)

    qpf = 10_000_000
    now_qpc = [100 * qpf]
    monkeypatch.setattr("vibqa.rt_play.shm_bridge.host_qpc", lambda: now_qpc[0])

    struct.pack_into("<II", ctl_buf, 0, MAGIC, VERSION)
    ctypes.c_int64.from_address(ctl_addr + 16).value = qpf
    ctypes.c_int32.from_address(ctl_addr + DATA_GEN).value = 1
    ctypes.c_int32.from_address(ctl_addr + SLOT_COUNT).value = 2
    ctypes.c_int64.from_address(ctl_addr + SLOT_STRIDE).value = slot_stride

    tap = LiveVideoTap(0)
    tap.qpc_freq = qpf
    tap._ctl = ctl_addr
    tap._data = data_addr
    tap._gen = 1
    tap._slots = 2
    tap._stride = slot_stride
    monkeypatch.setattr(tap, "_try_open", lambda: True)

    # 1) Test keep_alive non-downgrade when Streamer holds an active 1080p @ 30fps lease
    streamer_until = now_qpc[0] + 2 * qpf
    ctypes.c_int32.from_address(ctl_addr + WANT_FPS).value = 30
    ctypes.c_int32.from_address(ctl_addr + WANT_MAX_HEIGHT).value = 1080
    ctypes.c_int64.from_address(ctl_addr + WANT_UNTIL).value = streamer_until

    tap.keep_alive(active_sessions=1, seconds=3.0)
    assert ctypes.c_int32.from_address(ctl_addr + WANT_MAX_HEIGHT).value == 1080
    assert ctypes.c_int32.from_address(ctl_addr + WANT_FPS).value == 30
    assert ctypes.c_int64.from_address(ctl_addr + WANT_UNTIL).value == now_qpc[0] + 3 * qpf

    # Within 5.0 s grace after Streamer's lease (e.g. 2.5 s past streamer_until), must NOT downgrade!
    now_qpc[0] = streamer_until + int(2.5 * qpf)
    tap.keep_alive(active_sessions=1, seconds=1.5)
    assert ctypes.c_int32.from_address(ctl_addr + WANT_MAX_HEIGHT).value == 1080
    assert ctypes.c_int32.from_address(ctl_addr + WANT_FPS).value == 30

    # Past 5.0 s grace with no Streamer renewal -> cleanly downgrades to 480p @ 10fps!
    now_qpc[0] = streamer_until + int(6.0 * qpf)
    tap.keep_alive(active_sessions=1, seconds=1.5)
    assert ctypes.c_int32.from_address(ctl_addr + WANT_MAX_HEIGHT).value == 480
    assert ctypes.c_int32.from_address(ctl_addr + WANT_FPS).value == 10

    # 2) Test poll_jpeg channel order: pure red [255, 0, 0] in BGRA (0, 0, 255, 255) -> RGB (255, 0, 0)!
    bgra_fmt = next(iter(BGRA_FORMATS))
    red_bgra_row = bytes([0, 0, 255, 255]) * w + bytes([123]) * (row_stride - w * 4)
    raw_bgra = red_bgra_row * h
    struct.pack_into("<3q4I", data_buf, 0, 1, now_qpc[0], 42, w, h, row_stride, bgra_fmt)
    ctypes.memmove(data_addr + PIXEL_OFFSET, raw_bgra, len(raw_bgra))
    ctypes.c_int64.from_address(ctl_addr + PUBLISHED).value = 1

    shot_bgra = tap.poll_jpeg(quality=95, max_model_height=480)
    assert shot_bgra is not None
    with Image.open(io.BytesIO(shot_bgra.jpeg_bytes)) as im:
        r, g, b = im.getpixel((w // 2, h // 2))
        assert r > 245 and g < 10 and b < 10, f"Expected pure red RGB, got {(r, g, b)}"

    # Also test RGBA format bytes (255, 0, 0, 255) -> RGB (255, 0, 0)!
    rgba_fmt = next(iter(RGBA_FORMATS))
    red_rgba_row = bytes([255, 0, 0, 255]) * w + bytes([77]) * (row_stride - w * 4)
    raw_rgba = red_rgba_row * h
    slot1 = slot_stride
    struct.pack_into("<3q4I", data_buf, slot1, 2, now_qpc[0], 43, w, h, row_stride, rgba_fmt)
    ctypes.memmove(data_addr + slot1 + PIXEL_OFFSET, raw_rgba, len(raw_rgba))
    ctypes.c_int64.from_address(ctl_addr + PUBLISHED).value = 2

    shot_rgba = tap.poll_jpeg(quality=95, max_model_height=480)
    assert shot_rgba is not None
    with Image.open(io.BytesIO(shot_rgba.jpeg_bytes)) as im:
        r, g, b = im.getpixel((w // 2, h // 2))
        assert r > 245 and g < 10 and b < 10, f"Expected pure red RGB from RGBA, got {(r, g, b)}"

    # Prevent close() from calling Win32 UnmapViewOfFile on our local ctypes buffer
    tap._ctl = 0
    tap._data = 0


def test_chapter_writer_rotates_on_max_bytes(tmp_path: Path):
    now = 0.0
    payload = "x" * 600
    with ChapterWriter(tmp_path, interval_s=1800, max_bytes=1500, clock=lambda: now) as writer:
        for turn in range(6):
            writer.append("turns", {"turn": turn, "actor": "skill", "pad": payload})

    chapters = sorted((tmp_path / "chapters").iterdir())
    assert len(chapters) == 3
    seals = [metadata(c) for c in chapters]
    assert [s["streams"]["turns"]["rows"] for s in seals] == [2, 2, 2]
    assert [s["counters"]["records"] for s in seals] == [2, 4, 6]
