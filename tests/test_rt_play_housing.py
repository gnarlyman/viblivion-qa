"""Tests for `rt_play` housing cues, shop disambiguation, premature furnishing fails, and DLC slot shifts."""

from __future__ import annotations

from types import SimpleNamespace

from tests import test_rt_play_life as life
from vibqa.play import housing, market, quest_log, stash
from vibqa.rt_play import housing_cues, pilot
from vibqa.rt_play import moves as M

flying = life.flying


def _saved_session(
    *,
    cell: str = "0002C165",
    stages: dict[int, int] | None = None,
    items: list[dict] | None = None,
    plugins: list[str] | None = None,
    stash_state: dict | None = None,
):
    return SimpleNamespace(
        cur={
            "cell_id": cell,
            "pos": [0.0, 0.0, 0.0],
            "possessions": {
                "items_complete": True,
                "carry_capacity": 300.0,
                "carry_weight": 250.0,
                "items": list(items or ()),
            },
        },
        plugins=plugins,
        _stash=dict(stash_state or {"version": 1, "hours": 0.0, "containers": {}}),
        _fake_stages=dict(stages or {}),
        completed_quests=[],
    )


def _patch_fallback(monkeypatch):
    monkeypatch.setattr(housing_cues, "_play_housing", lambda: None)
    monkeypatch.setattr(quest_log, "stages_now", lambda s: getattr(s, "_fake_stages", {}))
    monkeypatch.setattr(quest_log, "over", lambda s: set())


def test_mograsha_shop_disambiguation_your_homes_and_stash_chore(flying, monkeypatch):
    s, p = flying(life._Mind("plan_1"))
    _patch_fallback(monkeypatch)
    monkeypatch.setattr(housing, "status", lambda *_a, **_k: [])
    s._fake_stages = {0x00085485: 30}
    s.cur["cell_id"] = "0002C165"
    s.cur["possessions"] = {
        "items_complete": True,
        "carry_capacity": 300.0,
        "carry_weight": 250.0,
        "items": [
            {"id": "00092023", "count": 1},
            {"id": "0005319E", "count": 1},
        ],
    }

    homes = housing_cues.homes_brief(s, s.cur)
    assert len(homes) == 1
    assert homes[0]["name"] == "My Imperial City House"
    assert homes[0]["city"] == "Imperial City"
    assert homes[0]["has_storage"] is True
    assert homes[0]["has_bed"] is True

    note = housing_cues.shop_note(s, s.cur)
    assert note is not None
    assert "Three Brothers Trade Goods" in note
    assert "Sergius Verus" in note
    assert "My Imperial City House" in note

    seen = {
        "place": "Three Brothers Trade Goods",
        "interior": True,
        "hp": 100,
        "max_hp": 100,
        "mp": 50,
        "max_mp": 50,
        "carry_weight": 250,
        "carry_capacity": 300,
        "nearby": [],
    }
    monkeypatch.setattr(
        stash,
        "own",
        lambda _s: {"00032F60": {"place": "My Imperial City House", "items": {}}},
    )
    monkeypatch.setattr(
        stash,
        "next_step",
        lambda _s, _o, _v: {"type": "travel", "query": "My Imperial City House"},
    )
    monkeypatch.setattr(
        market,
        "to_store",
        lambda _s: [(14.0, "Steel Mace", "00000D81", 1)],
    )
    monkeypatch.setattr(market, "packing", lambda _s: False)

    enriched = p._with_housing(seen)
    assert "not_your_house" in enriched
    assert "stash_chore" in enriched
    text = pilot.brief(enriched, "Play", None, [])
    assert "NOT YOUR HOUSE:" in text
    assert "STASH CHORE:" not in text

    chores = M._chores(enriched)
    assert any(m.key == "stash_now" and m.action == {"type": "stash"} for m in chores)
    exp_chores = M._chores({**enriched, "expedition_active": True})
    assert not any(m.key == "stash_now" for m in exp_chores)


def test_elara_stage_10_premature_furnishing_buy_fails_never_done(flying, monkeypatch):
    s, p = flying(life._Mind("plan_1"))
    _patch_fallback(monkeypatch)
    monkeypatch.setattr(housing, "status", lambda *_a, **_k: [])
    s._fake_stages = {0x00085485: 10}
    s.cur["cell_id"] = "0002C165"
    s.cur["possessions"] = {
        "items_complete": True,
        "items": [{"id": "0005319E", "count": 1}],
    }
    step = pilot.Step({"type": "buy", "item": "House Storage Area"}, "furnish")
    p.plan = pilot.Plan("Furnish shack.", [step], turn=0, journal=p._journal())
    monkeypatch.setattr(p, "_in_vain", pilot.RtPilot._in_vain.__get__(p, pilot.RtPilot))
    p._settle({"place": "Three Brothers Trade Goods", "nearby": []})
    assert step.state == "failed"
    assert step.state != "done"
    assert "stage 10 -> 20" in (p._wish or "")

    # Once stage reaches 20, furnishing purchase is allowed.
    s._fake_stages = {0x00085485: 20}
    assert housing_cues.premature_furnishing_reason(s, "House Storage Area") is None


def test_benirus_haunted_and_unfurnished_stash_reason(flying, monkeypatch):
    s, p = flying(life._Mind("plan_1"))
    _patch_fallback(monkeypatch)
    monkeypatch.setattr(stash, "own", lambda _s: {})
    monkeypatch.setattr(stash, "next_step", lambda _s, _o, _v: None)

    s._fake_stages = {0x0003636F: 40}
    homes = housing_cues.homes_brief(s, s.cur)
    assert homes[0]["stage_state"] == "haunted_until_cleared"
    assert homes[0]["has_storage"] is False
    assert homes[0]["has_bed"] is False
    step = pilot.Step({"type": "stash"}, "store")
    reason = p._in_vain(step, {})
    assert reason is not None and "stage 110" in reason

    s._fake_stages = {0x0003636F: 110}
    homes = housing_cues.homes_brief(s, s.cur)
    assert homes[0]["stage_state"] == "ready"
    assert homes[0]["has_storage"] is True
    assert homes[0]["has_bed"] is True


def test_dlc_slot_shift_preserves_master_cells_in_fallback_evaluate(monkeypatch):
    _patch_fallback(monkeypatch)
    plugins = [
        "Oblivion.esm",
        "DLCThievesDen.esp",  # slot 01
        "DLCFrostcrag.esp",   # slot 02
    ]
    s = _saved_session(
        stages={0x01003E84: 18, 0x02000D53: 20},
        items=[{"id": "02000D5D", "count": 1}],
        plugins=plugins,
    )
    rows = housing_cues.evaluate(s, s.cur)
    by_id = {r["home_id"]: r for r in rows}
    fc = by_id["frostcrag"]
    assert set(fc["cells"]) == {"0001540D", "00018093", "0001B836"}
    assert fc["has_storage"] is True

    db = by_id["dunbarrow"]
    assert {"0005D36A", "0003347A", "000C46F0"} <= set(db["cells"])
    assert {"01000CE6", "01000D94", "0100139D"} <= set(db["cells"])


def test_multicity_owned_homes_report_each_city_state(monkeypatch):
    _patch_fallback(monkeypatch)
    s = _saved_session(
        stages={0x00085485: 20, 0x00085484: 10},
        items=[{"id": "00092023", "count": 1}, {"id": "0005319E", "count": 1}],
    )
    homes = {r["city"]: r for r in housing_cues.homes_brief(s, s.cur)}
    assert homes["Imperial City"]["stage_state"] == "ready"
    assert homes["Imperial City"]["has_storage"] is True
    assert homes["Skingrad"]["stage_state"] == "visit_first"
    assert homes["Skingrad"]["has_storage"] is False
    # One storage-ready home clears upgrade prompts on all homes.
    assert "priority_upgrades" not in homes["Imperial City"]
    assert "priority_upgrades" not in homes["Skingrad"]


def test_mograsha_bravil_one_house_enough_guardrails(flying, monkeypatch):
    from vibqa.play import talk
    from vibqa.rt_play import commitment, focus

    s, p = flying(life._Mind("plan_1"))
    _patch_fallback(monkeypatch)
    monkeypatch.setattr(housing, "status", lambda *_a, **_k: [])
    # Owns My Imperial City House (with storage) and Bravil house at stage 20.
    s._fake_stages = {0x00085485: 30, 0x00085480: 20}
    s.cur["cell_id"] = "0002FF54"
    s.cur["possessions"] = {
        "items_complete": True,
        "items": [
            {"id": "0005319E", "count": 1},
            {"id": "00092023", "count": 1},
            {"id": "0004ED80", "count": 1},
            {"id": "0000000F", "count": 1200},
        ],
    }

    # fresh_lead_cards omits all Houses purchase leads once one home has storage.
    monkeypatch.setattr(
        talk,
        "leads",
        lambda _s: [
            {
                "title": "Buying a house in Leyawiin",
                "line": "Houses",
                "area": "Leyawiin",
                "start": "Ask Count",
            },
            {"title": "The Arena", "line": "Arena", "area": "Imperial City", "start": "Ask Owyn"},
        ],
    )
    leads = commitment.fresh_lead_cards(s, journal={})
    assert [row["title"] for row in leads] == ["The Arena"]

    # Stage-20 house furnishing quest does not bind Focus or appear in _leads_on.
    p.focus = focus.Focus("Buying a house in Bravil", "Furnish the house.")
    monkeypatch.setattr(quest_log, "current", lambda _s: {"Buying a house in Bravil": "Furnish the house."})
    assert p._on_quest() is False
    assert housing_cues.is_optional_house_quest(s, "Buying a house in Bravil") is True
    p._led = ((s.cur.get("cell_id"), p._news()), ["Buying a house in Bravil", "The Arena"])
    assert p._leads_on() == ["The Arena"]

    # Cosmetic furnishings are skipped cleanly; duplicate Storage Area skipped below 3000g.
    dining = pilot.Step({"type": "buy", "item": "House Dining Area"}, "furnish")
    hangings = pilot.Step({"type": "buy", "item": "House Wall Hangings"}, "decor")
    dup_storage = pilot.Step({"type": "buy", "item": "House Storage Area"}, "extra storage")
    assert "cosmetic" in (p._in_vain(dining, {}) or "")
    assert "cosmetic" in (p._in_vain(hangings, {}) or "")
    assert "3000 reserve" in (p._in_vain(dup_storage, {}) or "")

    # Chorrol Bedroom Area counts as storage when standing in Northern Goods and Trade.
    s.cur["cell_id"] = "00000807"
    s.cur["possessions"]["items"] = [{"id": "0000000F", "count": 5000}]
    assert housing_cues.unneeded_furnishing_reason(s, "House Bedroom Area") is None
    # Outside Chorrol, Bedroom Area is treated as cosmetic.
    s.cur["cell_id"] = "0002FF54"
    assert "cosmetic" in (housing_cues.unneeded_furnishing_reason(s, "House Bedroom Area") or "")

    # Stage-10 visit_first is still non-optional (visiting costs no gold).
    s._fake_stages = {0x00085485: 30, 0x00085480: 10}
    assert housing_cues.is_optional_house_quest(s, "Buying a house in Bravil") is False
    p.focus = focus.Focus("Buying a house in Bravil", "Visit your house.")
    monkeypatch.setattr(quest_log, "current", lambda _s: {"Buying a house in Bravil": "Visit your house."})
    assert p._on_quest() is True

    # When NO home has storage yet, stage-20 Storage Area is still permitted.
    s._fake_stages = {0x00085480: 20}
    s.cur["possessions"]["items"] = [{"id": "0004ED80", "count": 1}, {"id": "0000000F", "count": 1200}]
    assert housing_cues.has_sufficient_home(s) is False
    assert housing_cues.has_any_home(s) is True
    assert housing_cues.unneeded_furnishing_reason(s, "House Storage Area") is None
    assert "cosmetic" in (housing_cues.unneeded_furnishing_reason(s, "House Dining Area") or "")
    # Any owned home suppresses new Houses leads and redundant "Buy a house in town" asks.
    assert commitment.fresh_lead_cards(s, journal={}) == [
        {"title": "The Arena", "area": "Imperial City", "start": "Ask Owyn"}
    ]
    buy_topic = pilot.Step({"type": "ask", "ref": "00001234", "topic": "Buy a house in town"}, "buy")
    assert "one house is enough" in (p._in_vain(buy_topic, {}) or "")


def test_is_there_meant_place_and_stage10_dlc_key_guard(flying, monkeypatch):
    s, p = flying(life._Mind("plan_1"))
    monkeypatch.setattr(quest_log, "stages_now", lambda s: getattr(s, "_fake_stages", {}))
    monkeypatch.setattr(quest_log, "over", lambda s: set())
    monkeypatch.setattr(housing, "status", lambda *_a, **_k: [])
    monkeypatch.setattr(
        housing,
        "meant",
        lambda _s, q: "My Bravil House" if q.casefold() in ("my house", "home") else q,
    )
    s._fake_stages = {0x00085480: 20}
    s.cur["cell_id"] = "0002FF48"
    s.cur["possessions"] = {"items_complete": True, "items": [{"id": "0004ED80", "count": 1}]}
    assert p._is_there({"interior": True, "place": "My Bravil House"}, "my house") is True
    assert p._is_there({"interior": True, "place": "My Bravil House"}, "home") is True
    # Multi-floor cell match via home.cells even if display place name differs slightly.
    assert p._is_there({"interior": True, "place": "Bravil House Upper Floor"}, "my house") is True
    s.cur["cell_id"] = "0002FF54"
    assert p._is_there({"interior": True, "place": "The Fair Deal"}, "my house") is False

    # Mailed DLC teaser key at stage 10 must NOT mark Frostcrag or Deepscorn owned before stage 20.
    _patch_fallback(monkeypatch)
    plugins = ["Oblivion.esm", "DLCFrostcrag.esp", "DLCVileLair.esp"]
    dlc_s = _saved_session(
        stages={0x01000D53: 10, 0x020041C4: 10},
        items=[{"id": "01000D50", "count": 1}, {"id": "020046AD", "count": 1}],
        plugins=plugins,
    )
    assert housing_cues.evaluate(dlc_s, dlc_s.cur) == []
    assert housing_cues.has_any_home(dlc_s) is False

    dlc_s._fake_stages = {0x01000D53: 20, 0x020041C4: 10}
    rows = housing_cues.evaluate(dlc_s, dlc_s.cur)
    assert [r["home_id"] for r in rows] == ["frostcrag"]
    assert housing_cues.has_any_home(dlc_s) is True

