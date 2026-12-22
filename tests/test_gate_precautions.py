"""AI-363. Kvatch inventory and upper portal observations."""

from types import SimpleNamespace

import pytest

from vibqa.play import care, engagement, navguide


@pytest.fixture
def gate(monkeypatch):
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setenv("VIBQA_DUEL_RING_ENTRY", "1")
    monkeypatch.setenv("VIBQA_DUEL_ARROW_RESERVE", "1")
    return SimpleNamespace(
        opt=SimpleNamespace(goal="kvatch_sigil"), goal={"finish_targets": ["Sigil Stone"]},
        turns=[], pursuit=SimpleNamespace(pending=lambda _: False),
        apparel=SimpleNamespace(weapons={"000229BA": SimpleNamespace(skill="Blade")}),
        world=SimpleNamespace(door_link=lambda ref: {"000C529F": "000C6C2F"}.get(ref)),
    )


@pytest.fixture
def pack():
    return dict(mode=1, hp=128, nearby_ok=1, nearby=[], possessions=dict(
        carry_weight=184.75, carry_capacity=275, items_complete=True, items=[
            dict(id="000229BA", ft=33, equipped=True, count=1),
            dict(id="000872A5", ft=34, equipped=False, count=13),
            dict(id="000229C0", ft=34, equipped=False, count=20),
        ],
    ))


def test_arrow_reserve_previews_then_warns_once_and_never_drops(gate, pack, monkeypatch):
    preview = care.arrow_reserve(gate, pack, preview=True)
    assert preview["count"] == 13 and preview["weight_after"] == 171.75
    assert care.arrow_reserve(gate, pack) == preview
    assert not care.arrow_reserve(gate, pack)
    assert pack["possessions"]["items"][1]["count"] == 13
    pack["possessions"]["items"][1]["count"] = 15
    monkeypatch.delenv("VIBQA_DUEL_ARROW_RESERVE")
    assert not care.arrow_reserve(gate, pack)


@pytest.mark.parametrize("reason", [
    "bow", "unknown", "catalog", "equipped", "other", "incomplete", "enough", "over", "insufficient",
    "pursuit", "hostile", "unsampled", "menu", "dead", "goal",
])
def test_skip_unneeded_or_unsafe_arrow_advice(gate, pack, reason):
    source = pack["possessions"]
    if reason == "bow":
        gate.apparel.weapons["00001234"] = SimpleNamespace(skill="Marksman")
        source["items"].append(dict(id="00001234", ft=33, equipped=False, count=1))
    elif reason == "unknown":
        gate.apparel.weapons.clear()
    elif reason == "catalog":
        gate.apparel = None
    elif reason == "equipped":
        source["items"][1]["equipped"] = True
    elif reason == "other":
        source["items"].pop(1)
    elif reason == "incomplete":
        source["items_complete"] = False
    elif reason == "enough":
        source["carry_weight"] = 175
    elif reason == "over":
        source["carry_capacity"] = 175
        assert care.encumbrance(pack)
    elif reason == "insufficient":
        source["carry_weight"] = 190
    elif reason == "pursuit":
        gate.pursuit.pending = lambda _: True
    elif reason == "hostile":
        pack["nearby"] = [dict(hostile=1, dead=0, los=0)]
    elif reason == "unsampled":
        pack["nearby_ok"] = 0
    elif reason == "menu":
        pack["mode"] = 2
    elif reason == "dead":
        pack["hp"] = 0
    elif reason == "goal":
        gate.opt.goal = "other"
    assert care.arrow_reserve(gate, pack) is None


@pytest.fixture
def ring(gate):
    before = dict(cell_id="0x0001D0C8", pos=[0, 0, 3007], target=dict(form_type=24, ref="0x000C529F"))
    landing = dict(mode=1, nearby_ok=1, cell_id=before["cell_id"], cflags=1, pos=[0, 0, 4276],
                   world_frame=75030, nearby=[
                       dict(ft=36, dead=0, hostile=0, los=0, pos=[1140, 0, 4257],
                            ref="0xFF002092", base="0x0002D802"),
                       dict(ft=35, dead=0, hostile=0, los=0, pos=[1000, 0, 5229],
                            ref="0xFF002093", base="0x00047389"),
                   ])
    navguide.note_door_hop(gate, before, landing)
    return landing


def test_idle_pair_gets_one_stationary_probe_and_alerted_guard_gets_pull(gate, ring, monkeypatch):
    assert engagement.ring_entry(gate, ring)["watch"] == "FF002092"
    assert not engagement.ring_entry(gate, dict(ring, world_frame=75060))
    ring["nearby"][0]["hostile"] = 1
    assert engagement.ring_entry(gate, ring)["ref"] == "FF002092"
    monkeypatch.delenv("VIBQA_DUEL_RING_ENTRY")
    assert not engagement.ring_entry(gate, ring)


def test_no_ring_probe_for_cleared_landing_or_other_portal(gate, ring):
    ring["nearby"][1]["dead"] = 1
    assert not engagement.ring_entry(gate, ring)
    ring["nearby"][1]["dead"] = 0
    gate._door_hops[-1]["door"] = "000C529F"
    assert not engagement.ring_entry(gate, ring)


def test_ring_travel_stops_on_new_unseen_level_alert_only(gate, ring, monkeypatch):
    # Isolate the portal rule from ordinary pathgrid and lure decisions.
    monkeypatch.setattr(engagement, "plan", lambda *args: None)
    monkeypatch.setattr(engagement, "lure_path", lambda *args: None)
    foe = dict(ring["nearby"][0], hostile=1)
    obs = dict(ring, world_frame=75415, nearby=[foe])
    assert engagement.first_contact(gate, obs, set(), ring) == "FF002092"
    assert not engagement.first_contact(gate, obs, set(), obs)
    assert not engagement.first_contact(gate, obs, {"FF002092"}, ring)
    assert not engagement.first_contact(gate, dict(obs, world_frame=76000), set(), ring)
    upstairs = dict(obs, nearby=[dict(ring["nearby"][1], hostile=1)])
    assert not engagement.first_contact(gate, upstairs, set(), ring)
    monkeypatch.delenv("VIBQA_DUEL_RING_ENTRY")
    assert not engagement.first_contact(gate, obs, set(), ring)
