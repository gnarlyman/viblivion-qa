"""Parity and fast-path tests for Records.called, loot.places ownership filter, and wayside.spot."""

from __future__ import annotations

from types import SimpleNamespace

from vibqa.play import apparel, loot, wayside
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
    monkeypatch.setattr(wayside, "plants", lambda *_: [])
    monkeypatch.setattr(wayside.breath, "beside", lambda *_: None)

    sess = SimpleNamespace(cur={"pos": [0.0, 0.0, 0.0], "yaw_deg": 0.0, "rot": [0.0, 0.0, 0.0], "body": {}})
    assert wayside.spot(sess, sess.cur, set()) is None
    assert seen_reach == [wayside.ASIDE]
