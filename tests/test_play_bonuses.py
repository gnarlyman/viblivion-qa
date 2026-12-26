"""AI-364: enchanted things are worn when they help, instead of lying in a sack."""

from types import SimpleNamespace

from vibqa.play import apparel, bonuses, loot

RING, ROBE, CURSED, PLAIN = "00000051", "00000052", "00000053", "00000054"
GEAR = apparel.Catalog({
    RING: apparel.Piece("Ring of Vigor", 1 << 6, 0, 0.1, True), ROBE: apparel.Piece(
        "Robe of Glib Tongues", (1 << 2) | (1 << 3), 0, 1.0, True),
    CURSED: apparel.Piece("Cruel Ring", 1 << 7, 0, 0.1, True),
    PLAIN: apparel.Piece("Band", 1 << 7, 0, 0.1, False)})
UP = dict(effect="Fortify Attribute", magnitude=3, hostile=False, detrimental=False)
GIVES = {RING: [{**UP, "attribute": "Endurance"}], ROBE: [{**UP, "attribute": "Personality"}],
         CURSED: [{**UP, "attribute": "Speed"}, {**UP, "detrimental": True}]}


def _session(*items):
    return SimpleNamespace(apparel=GEAR, bonus_gear=GIVES, cur={"possessions": {"items": [
        dict(id=fid, ft=22, count=1, equipped=on) for fid, on in items]}})


def test_a_ring_goes_on_at_once_and_a_robe_waits_for_its_job():
    s = _session((RING, False), (ROBE, False), (CURSED, False), (PLAIN, False))
    assert bonuses.to_put_on(s) == ["Ring of Vigor"]
    rows = {r["name"]: r for r in bonuses.view(s)}
    assert set(rows) == {"Ring of Vigor", "Robe of Glib Tongues"}  # nothing that also harms
    assert rows["Robe of Glib Tongues"]["wear"] == "before you talk, buy or sell"
    assert rows["Robe of Glib Tongues"]["gives"] == ["Fortify Personality 3"]


def test_a_worn_ring_is_not_put_on_again():
    assert bonuses.to_put_on(_session((RING, True))) == []
    assert bonuses.view(SimpleNamespace(apparel=None, cur={})) == []


def test_a_ring_that_works_on_her_is_worn_whatever_the_list_says():
    # rt_shara_26 opened her pack for the Ring of the Vipereye after each of fifteen things she picked up.
    s = _session((RING, False))
    s.cur["possessions"]["effects"] = [{"code": "FOAT", "active": True, "source_id": RING}]
    assert bonuses.to_put_on(s) == []
    s.cur["possessions"]["effects"][0]["active"] = False
    assert bonuses.to_put_on(s) == ["Ring of Vigor"]


def test_what_the_inventory_does_not_show_is_not_looked_for_after_every_flower(monkeypatch):
    s, opened = _session((RING, False)), []
    s.cur["mode"], s._stash = 1, {"hours": 3.0}
    s.step = lambda turn, kind: opened.append(kind) or s.cur
    s.seq = 0
    run = loot._Search(s)
    monkeypatch.setattr(run, "show", lambda *a, **k: None)
    monkeypatch.setattr(run, "close", lambda: True)
    monkeypatch.setattr(loot, "_menu", lambda session: {"kind": "inventory"})
    for _ in range(3):
        assert run.dress() == []
    assert opened == ["loot_wear"]
    s._stash["hours"] = 10.0
    run.dress()
    assert opened == ["loot_wear"] * 2


def test_a_stored_piece_can_be_described_too():
    s = _session()
    assert bonuses.of(s, ROBE)["wear"] == "before you talk, buy or sell"
    assert [bonuses.of(s, f) for f in (CURSED, PLAIN, "0000FFFF")] == [None, None, None]


def test_two_rings_fit_and_the_better_of_two_amulets():
    up = {"effect": "Fortify Health", "magnitude": 5}
    ids = {"000000E1": ("Ring A", 64), "000000E2": ("Ring B", 64), "000000E3": ("Amulet A", 256),
           "000000E4": ("Amulet B", 256)}
    gear = apparel.Catalog({f: apparel.Piece(n, m, 0, 0.1, True) for f, (n, m) in ids.items()})

    def on(**worn):
        items = [dict(id=f, ft=22, count=1, equipped=bool(worn.get(f"x{f}"))) for f in ids]
        gives = {**dict.fromkeys(ids, [up]), "000000E3": [
            {"effect": "Fortify Skill", "skill": "Speechcraft", "magnitude": 10}]}  # helps with one job only
        return bonuses.to_put_on(SimpleNamespace(apparel=gear, bonus_gear=gives, cur={
            "possessions": {"items": items}}))

    assert on() == ["Ring A", "Ring B", "Amulet B"]
    assert on(x000000E1=True, x000000E3=True) == ["Ring B"]  # both rings name the right hand
    ids["000000E5"] = ("Ring C", 64)
    gear.by_id["000000E5"] = apparel.Piece("Ring C", 64, 0, 0.1, True)
    assert on(x000000E1=True, x000000E3=True) == ["Ring B"]  # two rings for one hand
