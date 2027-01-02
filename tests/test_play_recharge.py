"""A filled soul gem for an enchanted weapon that runs out (AI-898)."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

from vibqa.play import apparel, chores, field_repair, loot, recharge, staffs
from vibqa.play.ui import holdings
from vibqa.play.ui.memory import ui_memory

DAGGER, PLAIN, GRAND, COMMON, HOLLOW = (f"0000000{n}" for n in range(1, 6))
ARMS = {DAGGER: apparel.Weapon("Dagger of Frost", "Blade", False, 15, 1.4, 400, 8, True, 0.6, True, 3150),
        PLAIN: apparel.Weapon("Iron Dagger", "Blade", False, 5, 1.4, 70, 3, False, 0.6)}
NAMES = {DAGGER: "Dagger of Frost", PLAIN: "Iron Dagger", GRAND: "Grand Soul Gem", COMMON: "Common Soul Gem",
         HOLLOW: "Grand Soul Gem"}


def _her(left, gems=(GRAND, COMMON), hand=DAGGER, **more):
    items = [dict(id=f, ft=33, count=1, equipped=f == hand) for f in (DAGGER, PLAIN)]
    items += [dict(id=f, ft=38, count=1, equipped=False) for f in (HOLLOW, *gems)]
    return SimpleNamespace(
        cur={"mode": 1, "possessions": {"items_complete": True, "items": items}}, new_game=True,
        soul_gems={GRAND: 1600, COMMON: 800}, saved_charge={} if left is None else {DAGGER: left},
        apparel=apparel.Catalog({}, dict(ARMS)), broken_items=set(), saved_stats={"skills": {"Blade": 90}},
        name_of=lambda ref, base: NAMES.get(base), **more)


@pytest.mark.parametrize("left, gems, names", [
    (540.0, (GRAND, COMMON), ["Grand Soul Gem", "Common Soul Gem"]),  # both fit, the great one first
    (2000.0, (GRAND, COMMON), ["Common Soul Gem"]),  # of the great soul a third would be lost
    (2000.0, (GRAND,), None),
    (700.0, (GRAND,), ["Grand Soul Gem"]),
    (None, (GRAND, COMMON), None),  # full, for the save says nothing
    (0.0, (), None),  # the empty gem in the pack helps nobody
])
def test_a_soul_is_used_when_it_fits(left, gems, names):
    now = recharge.need(_her(left, gems))
    assert (now and now.gems) == names


def test_a_weapon_that_is_nearly_empty_takes_any_soul():
    s = _her(100.0)
    s.apparel.weapons[DAGGER] = replace(ARMS[DAGGER], charge=500)
    assert recharge.need(s).gems == ["Common Soul Gem"]


def test_it_is_for_the_weapon_she_fights_with_whatever_is_in_hand():
    assert recharge.need(_her(0.0, hand=PLAIN)).weapon == DAGGER


def test_the_game_says_when_it_is_empty():
    s = _her(None)
    recharge.observe(s, {**s.cur, "hud_since": ["The enchanted item does not have enough charge."]})
    assert s.saved_charge == {DAGGER: 0.0}
    recharge.observe(s, {**s.cur, "hud_since": ["Quicksaving..."]})
    assert recharge.need(s)


@pytest.fixture
def calm(monkeypatch):
    monkeypatch.setattr(recharge.foes, "hint", lambda session: None)


def test_only_in_peace_and_no_more_after_two_failures(monkeypatch, calm):
    s = _her(0.0)
    assert recharge.ready(s)
    s.cur["mode"] = 2
    assert not recharge.ready(s)
    s.cur["mode"] = 1
    monkeypatch.setattr(recharge, "work", lambda run: ([], "gem_not_opened"))
    assert recharge.tend(s)["failed"] and recharge.ready(s)
    assert recharge.tend(s) and recharge.tend(s) is None
    s = _her(0.0)
    monkeypatch.setattr(recharge.foes, "hint", lambda session: "someone is after you")
    assert recharge.tend(s) is None


def test_soul_after_soul_until_none_fits(monkeypatch, calm):
    s = _her(540.0)
    monkeypatch.setattr(recharge._Work, "open_pack", lambda self: True)
    monkeypatch.setattr(recharge._Work, "leave", lambda self: True)
    monkeypatch.setattr(recharge._Work, "another", lambda self, name, tried, kind: True)
    monkeypatch.setattr(recharge._Work, "scroll_to", lambda self, kind, name: {"i": 1})
    monkeypatch.setattr(recharge._Work, "row", lambda self, kind, *names: None)
    monkeypatch.setattr(recharge._Work, "wait_for", lambda self, kind: kind)
    used = []

    def pick(self, i):
        items = s.cur["possessions"]["items"]
        gem = next(x for x in items if x["id"] == (GRAND, COMMON)[len(used)])
        used.append(gem["id"])
        items.remove(gem)
        return "clicked"

    monkeypatch.setattr(recharge._Work, "pick", pick)
    assert recharge.tend(s)["recharged"] == ["Dagger of Frost"] * 2 and used == [GRAND, COMMON]
    assert s.saved_charge == {DAGGER: 2940.0}


def test_behind_an_empty_gem_the_filled_one_is_found(monkeypatch):
    """Both are called Grand Soul Gem. The empty one brings a notice, and the pack stays open."""
    run, opened, notices = recharge._Work(_her(0.0)), [], [{"kind": "message"}]

    def another(name, tried, kind):
        tried.add(len(tried))
        opened.append(name)
        return len(opened) == 2

    monkeypatch.setattr(run, "another", another)
    monkeypatch.setattr(run, "past", lambda menu: bool(notices and notices.pop()))
    monkeypatch.setattr(recharge.sigil.loot, "_menu", lambda session: {"kind": "inventory"})
    assert run.gem("Grand Soul Gem") and len(opened) == 2 and not notices


def test_it_comes_before_going_on_and_with_a_repair(monkeypatch, calm):
    s = _her(0.0)
    monkeypatch.setattr(recharge.foes, "blockers", lambda session, obs: [])
    assert "magic of her weapon" in field_repair.due(s)
    monkeypatch.setattr(recharge, "tend", lambda session: {"steps": 9, "frames": 30, "recharged": ["Dagger"]})
    monkeypatch.setattr(chores, "blade_to_mend", lambda session: None)
    monkeypatch.setattr(chores, "better_carried", lambda session: [])
    monkeypatch.setattr(chores, "_mend_round", lambda session, limit: {
        "outcome": "no_eligible_gear", "steps": 4, "frames": 100, "repairs": []})
    out = chores.repair(s)
    assert out["outcome"] == "complete" and out["recharged"] == ["Dagger"] and out["steps"] == 13
    assert "hint" not in out


def test_the_line_of_the_last_weapon_is_not_about_the_next():
    items = [{"id": "000914B5", "ft": 33, "count": 1, "equipped": True}]
    said = {"hud_since": ["The enchanted item does not have enough charge."], "possessions": {"items": items}}
    s = SimpleNamespace(saved_charge={})
    recharge.observe(s, said, said)
    assert s.saved_charge == {}
    recharge.observe(s, said, {"hud_since": []})
    assert s.saved_charge == {"000914B5": 0.0}


def test_the_model_reads_what_is_left_in_each(monkeypatch):
    monkeypatch.setattr(recharge, "to_fill", lambda session, obs: "")
    rod = staffs.Staff("000BE322", "Mankar Camoran's Staff", 7, "shock", 0, 263, 19, 5000)
    blade = SimpleNamespace(name="Daedric Dagger of Frost", charge=3150)

    def told(charges, held):
        items = [{"id": f, "ft": 33, "count": 1, "equipped": f == held}
                 for f in ("000BE322", "FF0060D3", "000912DD", "0003ACF7")]
        s = SimpleNamespace(saved_charge=charges, staffs={rod.form: rod},
                            name_of=lambda _, form: "Staff of Sickness",
                            apparel=SimpleNamespace(weapons={"FF0060D3": blade}))
        view = {"gear_priorities": {"1_weapon": {"wielding": "nothing: you fight bare-handed"}}}
        recharge.annotate(s, view, {"possessions": {"items": items}})
        return view["gear_priorities"]["1_weapon"]

    out = told({"000BE322": 9.0, "FF0060D3": 2700.0, "000912DD": 60.0}, "000BE322")
    assert out["charge_at_last_save"] == {
        "Mankar Camoran's Staff": "9 of 5000: empty, it does not shoot",
        "Daedric Dagger of Frost": "2700 of 3150", "Staff of Sickness": "60 left"}
    assert out["wielding"].startswith("Mankar Camoran's Staff: empty")
    assert told({}, "FF0060D3")["charge_at_last_save"] == {"Daedric Dagger of Frost": "full"}
    assert told({"FF0060D3": 0.0}, "FF0060D3")["charge_at_last_save"] == {
        "Daedric Dagger of Frost": "0 of 3150: empty, it strikes without magic"}


FIRE, WEAK = "000000F1", "000000F2"
RODS = {FIRE: staffs.Staff(FIRE, "Greater Staff of Fire", 80, "fire", 0, 20, 80, 1600),
        WEAK: staffs.Staff(WEAK, "Mankar Camoran's Staff", 7, "shock", 0, 263, 19, 5000)}


def _with_staff(form, left, blade=None, gems=(GRAND, COMMON), hand=DAGGER):
    s = _her(blade, gems, hand=hand, staffs=dict(RODS), _stash={"staff_shots": {form: 20}})
    s.cur["possessions"]["items"].append(dict(id=form, ft=33, count=1, equipped=hand == form))
    s.saved_charge[form] = left
    s.name_of = lambda ref, base: {**NAMES, recharge.STAR: "Azura's Star"}.get(base)
    return s


def test_a_good_staff_is_filled_when_the_blade_needs_no_soul():
    now = recharge.need(_with_staff(FIRE, 140.0))
    assert now.weapon == FIRE and now.gems == ["Common Soul Gem"]  # the great one stays for the blade
    assert recharge.need(_with_staff(FIRE, 140.0, blade=0.0)).weapon == DAGGER  # the blade comes first
    assert recharge.need(_with_staff(FIRE, 140.0, gems=(GRAND,))) is None


def test_a_weak_staff_only_when_she_holds_it():
    assert recharge.need(_with_staff(WEAK, 9.0)) is None
    assert recharge.need(_with_staff(WEAK, 9.0, hand=WEAK)).weapon == WEAK


def _kept(session):
    """Staffs that have a use, by what is left in them or by a soul that is worth it."""
    shoot, dry = holdings._staffs(session)
    return shoot | dry


def test_a_staff_that_waits_for_its_soul_is_not_sold():
    assert _kept(_with_staff(FIRE, 10.0)) == {FIRE}
    assert _kept(_with_staff(FIRE, 10.0, gems=())) == set()


def test_a_filled_staff_shoots_again():
    s = _with_staff(FIRE, 0.0)
    assert staffs.carried(s) == []
    recharge._filled(s, recharge.need(s), 800)
    assert staffs.carried(s)[0][1] == 10


def test_azuras_star_counts_by_what_the_save_says_and_stays(monkeypatch):
    s = _her(0.0, gems=(recharge.STAR,))
    s.name_of = lambda ref, base: {**NAMES, recharge.STAR: "Azura's Star"}.get(base)
    assert recharge.need(s) is None  # nothing in it
    s.saved_souls = {recharge.STAR: 1600}
    now, run = recharge.need(s), recharge._Work(s)
    assert now.gems == ["Azura's Star"]
    menu = {"kind": recharge.KIND}
    monkeypatch.setattr(run, "gem", lambda name: True)
    monkeypatch.setattr(run, "scroll_to", lambda kind, name: {"i": 1})
    monkeypatch.setattr(run, "pick", lambda i: menu.update(kind="inventory") or "clicked")
    monkeypatch.setattr(run, "row", lambda *_: None)
    monkeypatch.setattr(run, "wait_for", lambda kind: kind)
    monkeypatch.setattr(recharge.sigil.loot, "_menu", lambda session: menu)
    assert run.fill(now) == "done" and s.saved_charge == {DAGGER: 1600.0} and s.saved_souls == {}


@pytest.mark.parametrize("spent", [True, False])
def test_a_save_read_while_the_menu_is_open_may_no_longer_name_the_gem(monkeypatch, spent):
    """It ended vanilla_new_knight_056 with KeyError: '00000192'. And a gem that is merely no longer named has
    not been used."""
    caught = "00000192"
    s = _her(0.0, gems=(caught,))
    s.name_of = lambda ref, base: {**NAMES, caught: "Black Soul Gem"}.get(base)
    s.saved_souls = {caught: 1600}
    now, run = recharge.need(s), recharge._Work(s)
    monkeypatch.setattr(run, "gem", lambda name: True)
    monkeypatch.setattr(run, "scroll_to", lambda kind, name: {"i": 1})
    monkeypatch.setattr(run, "row", lambda *_: None)
    monkeypatch.setattr(run, "wait_for", lambda kind: kind)
    monkeypatch.setattr(run, "step", lambda *_: None)
    monkeypatch.setattr(recharge.sigil.loot, "_menu", lambda session: {"kind": recharge.KIND})

    def pick(i):
        s.saved_souls = {}
        if spent:
            items = s.cur["possessions"]["items"]
            s.cur["possessions"]["items"] = [x for x in items if int(x["id"], 16) != int(caught, 16)]
        return "clicked"

    monkeypatch.setattr(run, "pick", pick)
    assert run.fill(now) == ("done" if spent else "nothing_used")
    assert s.saved_charge == ({DAGGER: 1600.0} if spent else {DAGGER: 0.0})


def test_the_souls_she_caught_herself_are_read_from_the_save(monkeypatch):
    rows = [(0x193, 1, [[(0x2F, 5)]]), (0x15B8E, 2, [[(0x2F, 3)]]), (0x23D69, 1, []),
            (0x10, 1, [[(0x2F, 0)]])]
    monkeypatch.setattr(recharge.probe_saves, "_read_record", lambda *_: (None, None))
    monkeypatch.setattr(recharge.probe_saves, "_player_contents", lambda *_, **__: (rows, ()))
    assert recharge.souls("x") == {"00000193": 1600, "00015B8E": 800}


# AI-911: what Calindil's shelf asked in labgem_1, and what a gem is worth by what is in it.
FULL_ONE = {40: 150, 80: 300, 150: 800, 350: 1200, 500: 1600}
WORTH = {"grand soul gem": {200: 0, **FULL_ONE},
         "greater soul gem": {100: 0, 40: 150, 80: 300, 150: 800, 350: 1200},
         "common soul gem": {50: 0, 40: 150, 80: 300, 150: 800}, "lesser soul gem": {25: 0, 40: 150, 80: 300},
         "petty soul gem": {10: 0, 40: 150}}
SHELF = {("Common Soul Gem", 141): 1, ("Common Soul Gem", 71): 1, ("Grand Soul Gem", 264): 1,
         ("Grand Soul Gem", 877): 1, ("Grand Soul Gem", 141): 1, ("Grand Soul Gem", 351): 3,
         ("Greater Soul Gem", 71): 2, ("Lesser Soul Gem", 141): 3, ("Lesser Soul Gem", 44): 1,
         ("Petty Soul Gem", 71): 2}


def test_the_price_tells_a_filled_gem_from_an_empty_one():
    assert recharge.souls_of(SHELF, WORTH) == {
        ("Common Soul Gem", 141): 300, ("Common Soul Gem", 71): 150, ("Grand Soul Gem", 264): 800,
        ("Grand Soul Gem", 877): 1600, ("Grand Soul Gem", 141): 300, ("Grand Soul Gem", 351): 0,
        ("Greater Soul Gem", 71): 150, ("Lesser Soul Gem", 141): 300, ("Lesser Soul Gem", 44): 0,
        ("Petty Soul Gem", 71): 150}
    assert recharge.souls_of([("Grand Soul Gem", 351)], WORTH) == {}  # empty, or a greater soul at 1.003
    assert recharge.souls_of([], WORTH) == {}


def test_the_cheapest_charge_is_bought_and_nothing_too_great():
    goods = {k: (soul, SHELF[k]) for k, soul in recharge.souls_of(SHELF, WORTH).items() if soul}
    want = recharge.choose(goods, [3150.0], 2800.0)
    assert want["Grand Soul Gem", 264] == 1 and ("Grand Soul Gem", 877) not in want
    given = sum(goods[k][0] * n for k, n in want.items())
    assert 2900 <= given <= 3150 and all(n <= goods[k][1] for k, n in want.items())
    assert recharge.choose(goods, [3150.0], 300.0) == {("Grand Soul Gem", 264): 1}
    assert recharge.choose(goods, [200.0], 2800.0) in (
        {("Greater Soul Gem", 71): 1}, {("Petty Soul Gem", 71): 1}, {("Common Soul Gem", 71): 1})
    assert recharge.choose(goods, [100.0], 2800.0) == {} == recharge.choose(goods, [3150.0], 70.0)
    twice = recharge.choose(goods, [3150.0, 1600.0], 9000.0)  # the second weapon gets what is left
    assert all(n <= goods[k][1] for k, n in twice.items()) and twice["Grand Soul Gem", 877] == 1


def _at_the_shop(left=0.0, gold=28274, gems=(), odds=0.54, **more):
    s = _her(left, gems, gem_values=WORTH, **more)
    s.cur["possessions"]["items"].append(dict(id="0000000F", ft=0, count=gold))
    s.shelves = SimpleNamespace(having=lambda want, level: {"0001D214": odds})
    s.world = SimpleNamespace(_providers=[SimpleNamespace(ref=0x1D214, name="Calindil")])
    return s


def test_when_a_shop_is_searched_for_souls(monkeypatch):
    monkeypatch.setattr(recharge.market.loot, "_hours", lambda session: 100.0)
    assert recharge.sold_by(_at_the_shop(), "Calindil")
    assert not recharge.sold_by(_at_the_shop(), "Emfrid")
    assert not recharge.sold_by(_at_the_shop(left=2000.0), "Calindil")  # enough is left
    assert not recharge.sold_by(_at_the_shop(left=None), "Calindil")  # full
    assert not recharge.sold_by(_at_the_shop(gems=(COMMON,)), "Calindil")  # a soul is in the pack
    assert not recharge.sold_by(_at_the_shop(gold=300), "Calindil")  # they are dear
    s = _at_the_shop()
    ui_memory(s).sold_out["Calindil", recharge.FILLED] = 90.0
    assert not recharge.sold_by(s, "Calindil")


@pytest.mark.parametrize("empty_one", [False, True])
def test_what_fits_is_bought_from_the_right_row(monkeypatch, empty_one):
    s, clicked = _at_the_shop(left=2300.0 - 1600), []
    s.name_of = lambda ref, base: NAMES.get(base)
    held = {}
    page = {"options": [dict(i=n, label=name, stats={"value": price, "count": count})
                        for n, ((name, price), count) in enumerate(SHELF.items())]}
    monkeypatch.setattr(recharge.market, "_pages", lambda run, tab: iter([page]))
    monkeypatch.setattr(loot, "belongings_counts", lambda session: dict(held))
    monkeypatch.setattr(loot, "_menu", lambda session: {"barter": {"your_gold": 27000}})

    def purchase(run, label, count, price):
        clicked.append((label, price, count))
        form = HOLLOW if empty_one else COMMON
        held[form] = held.get(form, 0) + count
        return "bought"

    monkeypatch.setattr(recharge.market, "_purchase", purchase)
    out = recharge.buy(s)
    assert ("Grand Soul Gem", 264, 1) in clicked and not any(p in (351, 44) for _, p, _ in clicked)
    assert out["your_gold"] == 27000
    assert bool(out["bought"]) is not empty_one and ("empty_ones_bought" in out) is empty_one


def test_who_sells_souls_is_asked_once_an_hour_and_not_in_every_cell(monkeypatch):
    asked = []
    monkeypatch.setattr(recharge, "_budget", lambda session: 900)
    monkeypatch.setattr(recharge, "lacks", lambda session: 100)
    monkeypatch.setattr(recharge, "_sellers", lambda session, odds: {"0001": 1.0})
    monkeypatch.setattr(recharge.market, "_open_shop", lambda session, refs: (
        asked.append(session.cur["cell_id"]) or ("Calindil", "Imperial City", "")))
    s = SimpleNamespace(cur={"cell_id": "A", "game_hour": 9.1})
    said = recharge.shop_text(s)
    s.cur = {"cell_id": "B", "game_hour": 9.8}
    assert "Calindil" in said and recharge.shop_text(s) == said and asked == ["A"]
    s.cur = {"cell_id": "B", "game_hour": 10.0}
    assert recharge.shop_text(s) == said and asked == ["A", "B"]


def test_the_way_to_a_soul(monkeypatch):
    """The user: "Finding azura's star is something the agents should strive for"."""
    told = {"status": "not begun"}
    monkeypatch.setattr(recharge.quest_guide, "toward", lambda session, form: (
        told["status"], "Bring Glow Dust to the shrine."))
    monkeypatch.setattr(recharge.leveling, "current", lambda session: {"level": told.get("level", 20)})
    monkeypatch.setattr(recharge, "shop_text", lambda session: told.get("shop", ""))
    monkeypatch.setattr(recharge.skills, "_hostiles", lambda obs, reach: told.get("near", []))

    def way(gems=(), **now):
        told.update({"status": "not begun", "level": 20, "shop": "", "near": []} | now)
        s = _her(0.0, gems)
        return recharge.to_fill(s, s.cur)

    assert "never used up. The quest Azura is worth setting out for" in way() and "Glow Dust" in way()
    assert "Go on with the quest Azura" in way(status="open")
    assert way(status="done") == "" == way(level=1) == way(gems=(COMMON,)) == way(near=[1])
    assert way(shop="Calindil in Imperial City").startswith("A soul gem that has a soul in it: talk to Cal")
    assert way(gems=(recharge.STAR,)) == ""  # empty: nothing to strive for, but a shop still helps
    assert "Azura" not in way(gems=(recharge.STAR,), shop="Calindil")


def test_the_game_data_gives_what_a_gem_is_worth():
    import struct

    def gem(name, value, soul):
        subs = [(b"FULL", name + b"\0"), (b"DATA", struct.pack("<If", value, 0.5)), (b"SOUL", bytes([soul]))]
        return b"".join(k + struct.pack("<H", len(d)) + d for k, d in subs)

    rows = [(b"SLGM", 1, gem(b"Grand Soul Gem", 200, 0)), (b"SLGM", 2, gem(b"Grand Soul Gem", 500, 5)),
            (b"SLGM", 3, gem(b"Soul Tomato", 250, 0))]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(recharge.E, "records", lambda paths, kinds: iter(rows))
        assert recharge._values.__wrapped__((), "") == {"grand soul gem": {200: 0, 500: 1600}}


def test_a_sword_with_its_magic_comes_before_a_quicker_dagger_without():
    """Urzara fought with an empty Mehrunes' Razor, and the user asked why not with Dawnfang."""
    razor, dawn = (apparel.Weapon("Mehrunes Razor", "Blade", False, 19, 1.4, 1200, 9, True, 0.8, True, 8000),
                   apparel.Weapon("Dawnfang", "Blade", False, 21, 0.9, 588, 39, True, 1.0, True, 2200))
    s = _her(0.0)
    s.apparel.weapons.update({DAGGER: razor, PLAIN: dawn})
    assert [a.name for a in holdings.arms(s)] == ["Dawnfang", "Mehrunes Razor"]
    view = {"gear_priorities": {"1_weapon": {}}}
    holdings.annotate(s, view)
    better, = view["gear_priorities"]["1_weapon"]["carried_better"]
    assert better["name"] == "Dawnfang" and better["strikes_harder_by"] == "52%"
    s.saved_charge = {DAGGER: 8000.0, PLAIN: 0.0}  # and the other way round
    view = {"gear_priorities": {"1_weapon": {}}}
    holdings.annotate(s, view)
    assert view == {"gear_priorities": {"1_weapon": {}}}
