"""A shop in few decisions: mend, wear, look through the whole stock (AI-364). All from nat_01_zn."""

from types import SimpleNamespace

import pytest

from vibqa.play import apparel, care, chores, loot, market, preparation, protocol, skills, v3
from vibqa.play.nav import walker
from vibqa.play.session import PlaySession


def _piece(name, base, mask=1 << 13, heavy=True):
    return apparel.Piece(name, mask, base, 5.0, False, heavy)


IRON, FUR, STEEL = "000352C1", "00025056", "00023923"
PIECES = {IRON: _piece("Iron Shield", 7.0), FUR: _piece("Fur Shield", 4.0, heavy=False),
          STEEL: _piece("Steel Shield", 9.0)}


def _session(*items, broken=()):
    return SimpleNamespace(
        apparel=apparel.Catalog(PIECES),
        opt=SimpleNamespace(width=640, height=480), broken_items=set(broken),
        name_of=lambda ref, fid: PIECES[fid].name if fid in PIECES else fid,
        cur={"mode": 2, "top_menu": 1008, "possessions": {"items_complete": True, "items": [
            dict(id=i, count=1, equipped=e) for i, e in items]}})


def test_a_mended_shield_in_the_pack_is_put_on_and_none_is_wanted():
    s = _session((FUR, True), (IRON, False))
    assert chores.better_carried(s) == ["Iron Shield"]
    needs = {"gear": {"missing": {"shield": "Fur Shield"}}}
    assert not preparation.wants_shield(s, needs, 388)
    assert chores.better_carried(_session((FUR, True), (IRON, False), broken=[IRON])) == []
    assert chores.better_carried(_session((IRON, True), (FUR, False))) == []
    assert chores.better_carried(_session((IRON, True), (STEEL, False))) == ["Steel Shield"]


def test_a_badly_worn_cuirass_is_paid_for_without_hammers(monkeypatch):
    s = _session()
    most = preparation.smith_most(s, 388)
    assert preparation.worth_paying(100, 0.37, most)  # the user's case
    assert not preparation.worth_paying(100, 0.60, most) and not preparation.worth_paying(160, 0.1, most)
    s.cur["possessions"]["items"] = [dict(id="0000000C", count=2)]
    assert preparation.smith_most(s, 388) == preparation.SMITH_MOST


def _shop(monkeypatch, s, pages):
    """Pages of the armor tab. The Repair Hammer is on the tools tab."""
    at = {"tab": "weapons tab", "page": 0, "ask": None, "gold": 388}

    def menu(session):
        if s.cur["mode"] == 1:
            return {}
        if at["ask"]:
            return {"kind": "message", "text": [f"Buy {at['ask']} for 95 gold?"],
                    "options": [dict(i=0, label="Yes"), dict(i=1, label="No")]}
        rows = {market.ARMOR_TAB: pages, market.TOOLS_TAB: [["Repair Hammer"]]}.get(at["tab"], [[]])
        opts = [dict(i=n, label=x, stats={"value": 95, **({"armor": 1} if "Shield" in x else {})})
                for n, x in enumerate(rows[at["page"]])]
        opts += [dict(i=20 + n, label=t.capitalize()) for n, t in enumerate(market.TABS) if t != at["tab"]]
        opts += [dict(i=30, label="Scroll down")] if at["page"] + 1 < len(rows) else []
        opts += [dict(i=31, label="Scroll up")] if at["page"] else []
        return {"kind": "container", "showing": "container", "options": opts,
                "barter": {"your_gold": at["gold"]}}

    def pick(session, i):
        if at["ask"]:
            if i == 0:
                at["gold"] -= 95
                s.cur["possessions"]["items"].append(dict(id=STEEL, count=1, equipped=False))
            at["ask"] = None
        elif 20 <= i < 30:
            at.update(tab=market.TABS[i - 20], page=0)
        elif i in (30, 31):
            at["page"] += 1 if i == 30 else -1
        else:
            at["ask"] = pages[at["page"]][i]
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    def leave(run):
        s.cur["mode"] = 1
        return True

    monkeypatch.setattr(loot, "_menu", menu)
    monkeypatch.setattr(skills, "menu_select", pick)
    monkeypatch.setattr(market, "_leave", leave)
    monkeypatch.setattr(loot._Search, "wear", lambda self, names: names)


def test_the_whole_stock_is_searched_and_the_shield_on_the_last_page_bought(monkeypatch):
    s = _session((IRON, True))
    _shop(monkeypatch, s, [["Fur Shield", "Iron Shield"], ["Rasheda's Special"], ["Steel Shield"]])
    out = market.buy(s)
    assert [r["item"] for r in out["better_than_yours"]] == ["Steel Shield"] and out["repair_hammers"]
    assert out["armor_for_sale"] == 3 and market._prices(s) == {"shield": 95}
    out = market.buy(s, "steel shield")
    assert out["outcome"] == "bought" and out["your_gold"] == 293 and out["put_on"] == ["Steel Shield"]
    s.cur["mode"] = 2
    out = market.buy(s, "Daedric Shield")
    assert out["outcome"] == "not_for_sale" and "they_have" not in out


def test_a_name_that_is_a_little_off_is_told_the_right_one(monkeypatch):
    s = _session((IRON, True))
    _shop(monkeypatch, s, [["Battlehorn Bedroom", "Battlehorn Barracks"], ["Iron Shield"]])
    out = market.buy(s, "Battlehorn Castle Barracks")
    assert out["outcome"] == "not_for_sale" and out["they_have"] == ["Battlehorn Barracks"]
    assert "Battlehorn Barracks" in out["hint"]
    assert not market._like("shield", {"Iron Shield"}) and not market._like("steel shield", {"Iron Shield"})


def test_the_one_ware_that_a_name_can_stand_for_is_bought(monkeypatch):
    """Veyra asked five times for the "Deepscorn Bedroom", which is sold as "Deepscorn Bedroom Area"."""
    s = _session((IRON, True))
    s.names_index = SimpleNamespace(names={STEEL: "Steel Shield", "00000001": "Steel Shield of Mirrors"})
    _shop(monkeypatch, s, [["Fur Shield"], ["Steel Shield"]])
    out = market.buy(s, asked := "Steel Shield Receipt")
    assert (out["outcome"], out["item"], out["asked_for"]) == ("bought", "Steel Shield", asked)
    # A thing of that name exists, or two wares could be meant: she is asked back.
    s.cur["mode"] = 2
    out = market.buy(s, "Steel Shield of Mirrors")
    assert out["outcome"] == "not_for_sale" and out["they_have"] == ["Steel Shield"]
    _shop(monkeypatch, s, [["Deepscorn Bedroom Area", "Deepscorn Bedroom Receipt"]])
    assert market.buy(s, "Deepscorn Bedroom")["outcome"] == "not_for_sale"


def test_nothing_better_is_said_plainly(monkeypatch):
    s = _session((FUR, True), (IRON, False))  # the better one in the pack counts
    _shop(monkeypatch, s, [["Fur Shield", "Iron Shield"]])
    out = market.buy(s)
    assert not out["better_than_yours"] and "nothing you can afford" in out["hint"]


@pytest.mark.parametrize("now,until,hours", [(19.2, 8, 13), (8.5, 8, 24), (7.5, 8, 1), (23.0, 0, 1)])
def test_waiting_for_a_shop_to_open_is_one_action(monkeypatch, now, until, hours):
    s = SimpleNamespace(cur={"mode": 1, "game_hour": now})
    asked = []

    def step(self, action, kind, frames=6):
        s.cur = {"mode": 2} if kind == "wait_open" else {"mode": 1, "game_hour": float(until)}

    monkeypatch.setattr(loot._Search, "step", step)
    monkeypatch.setattr(loot, "_menu", lambda session: {
        "kind": "sleep_wait", "options": [dict(i=0, label="Wait"), dict(i=1, label="Cancel")]})
    monkeypatch.setattr(skills, "_hostiles", lambda *a: [])
    monkeypatch.setattr(skills, "set_hours", lambda session, n: asked.append(n) or dict(
        outcome="set", steps=1, frames=1))
    monkeypatch.setattr(skills, "menu_select", lambda session, i: dict(outcome="clicked", steps=1, frames=1))
    out = chores.wait_until(s, until)
    assert out["outcome"] == "waited" and asked == [hours] and out["game_hour"] == until


def test_wait_until_takes_an_hour_of_the_day():
    def reply(**action):
        action["type"] = "wait_hour"
        return v3.validate_reply_v3(dict(action=action, why="w"), clean=True)["action"]

    assert reply() == {"type": "wait_hour"} and reply(until=8) == {"type": "wait_hour", "until": 8}
    for bad in (24, -1, "8", True):
        with pytest.raises(protocol.ActionError):
            reply(until=bad)


@pytest.mark.parametrize("hour,at_door,waited", [
    (3.8, True, 9), (20.0, True, 9), (12.0, True, None), (3.8, False, None)])
def test_waiting_at_a_locked_shop_at_night_is_waiting_for_it_to_open(monkeypatch, hour, at_door, waited):
    """onward_try_002 waited "for business hours" with full magicka: no hour passed."""
    s = PlaySession.__new__(PlaySession)
    s.goal, s.cur = "", {"game_hour": hour}
    monkeypatch.setattr(skills, "locked_target", lambda obs: "0001A2B3" if at_door else None)
    monkeypatch.setattr(chores, "wait_until", lambda session, until: {"outcome": "waited", "until": until})
    monkeypatch.setattr(care, "wait_hour", lambda session: {"outcome": "restored"})
    assert s._wait_or_mend().get("until") == waited


@pytest.mark.parametrize("hour,career,waited", [(11.1, True, 12), (23.5, True, 0), (11.1, False, None)])
def test_an_hour_asked_for_with_nothing_to_recover_passes_all_the_same(monkeypatch, hour, career, waited):
    s = PlaySession.__new__(PlaySession)
    s.goal, s.new_game, s.cur = "", career, {"game_hour": hour}
    monkeypatch.setattr(skills, "locked_target", lambda obs: None)
    monkeypatch.setattr(chores, "wait_until", lambda session, until: {"outcome": "waited", "until": until})
    monkeypatch.setattr(care, "wait_hour", lambda session: {"outcome": "mp_full"})
    assert s._wait_or_mend().get("until") == waited


def _list_that_moves(monkeypatch, *pages):
    """Each click that fails shows the next page of (label, value) rows."""
    pages, asked = list(pages), []
    s = SimpleNamespace(cur={}, opt=SimpleNamespace(width=640, height=480))
    monkeypatch.setattr(v3, "menu_of", lambda *a, **k: {"options": [
        dict(i=i, label=label, stats={"value": value}) for i, (label, value) in enumerate(pages[0])]})

    def menu_select(session, option):
        asked.append(option)
        if len(pages) == 1:
            return dict(outcome="clicked", steps=1, frames=9)
        pages.pop(0)
        return dict(outcome="recheck_list", steps=1, frames=9)

    monkeypatch.setattr(skills, "menu_select", menu_select)
    return s, asked


def test_a_row_that_moved_is_picked_where_it_is_now(monkeypatch):
    s, asked = _list_that_moves(monkeypatch, [("Club", 2), ("Boots", 3)], [("Boots", 3), ("Torch", 0)])
    assert skills.select_row(s, 1) == dict(outcome="clicked", steps=2, frames=18) and asked == [1, 0]
    # Two of them, or none: which one she meant is hers to say.
    for page in ([("Boots", 3), ("Boots", 3)], [("Boots", 9)]):
        s, asked = _list_that_moves(monkeypatch, [("Club", 2), ("Boots", 3)], page)
        assert skills.select_row(s, 1)["outcome"] == "recheck_list" and asked == [1]


def test_three_hammers_are_bought_for_the_field_where_they_are_sold():
    s = _session()
    s.cur["possessions"]["items"] = [dict(id="0000000F", count=393)]
    assert market.hammers_short(s, "Rasheda") == 10  # well off: what Kvatch asks for
    s.cur["possessions"]["items"][0]["count"] = 200
    assert market.hammers_short(s, "Rasheda") == 3 and market.hammers_short(s, "Emfrid") == 0
    s.cur["possessions"]["items"].append(dict(id="0000000C", count=2))
    assert market.hammers_short(s, "Rasheda") == 1
    s.cur["possessions"]["items"][0]["count"] = 100
    assert market.hammers_short(s, "Rasheda") == 0


def test_a_missing_piece_is_bought_when_it_is_a_small_part_of_the_purse(monkeypatch):
    s = _session()
    s.cur["possessions"]["items"] = [dict(id="0000000F", count=620)]
    monkeypatch.setattr(market.readiness, "report", lambda session, obs: {"needs": {"gear": {
        "missing": {"hands": "Iron Gauntlets", "shield": "Iron Shield"}}}})
    gloves = {"item": "Steel Gauntlets", "slot": "hands", "price": 86}
    offers = [{"item": "Rasheda's Special", "slot": "hands", "price": 6896}, gloves,
              {"item": "Steel Boots", "slot": "feet", "price": 60}]  # that slot is good enough already
    assert market.to_buy(s, offers) == [gloves]
    s.cur["possessions"]["items"][0]["count"] = 250
    assert market.to_buy(s, offers) == []


def test_a_hall_is_searched_once(monkeypatch):
    s = SimpleNamespace(_stash={"hours": 10.0}, cur={"mode": 1, "cell_id": "0x1", "cflags": 1},
                        world=SimpleNamespace(region=lambda cell: "Chorrol"))
    monkeypatch.setattr(protocol, "is_interior", lambda obs: True)
    monkeypatch.setattr(loot, "places", lambda *a, **k: [])
    monkeypatch.setattr(skills, "_hostiles", lambda *a: [])
    monkeypatch.setattr(loot._Search, "wear", lambda self, names: [])
    monkeypatch.setattr(loot.bonuses, "to_put_on", lambda session: [])
    monkeypatch.setattr(chores, "better_carried", lambda session: [])
    assert loot.loot(s)["outcome"] == "nothing_here"
    assert loot.loot(s)["outcome"] == "already_searched"
    s._stash["hours"] = 90.0  # three days later it is worth another look
    assert loot.loot(s)["outcome"] == "nothing_here"
    s.world.region = lambda cell: ""  # a cave is another matter
    assert loot.loot(s)["outcome"] == "nothing_here" and loot.loot(s)["outcome"] == "nothing_here"


def test_buy_needs_an_open_shop():
    def reply(menu="container", **action):
        return v3.validate_reply_v3(dict(action=dict(type="buy", **action), why="w"), clean=True,
                                    menu_kind=menu)["action"]

    assert reply() == {"type": "buy"}
    assert reply(item="Repair Hammer", count=5) == {"type": "buy", "item": "Repair Hammer", "count": 5}
    assert reply("spell_shop", item="Protect") == {"type": "buy", "item": "Protect"}
    for bad in (dict(menu=None), dict(count=5), dict(item=""), dict(item="x", count=0),
                dict(menu="spell_shop")):
        with pytest.raises(protocol.ActionError):
            reply(**bad)


def test_running_to_and_fro_past_a_point_is_noticed():
    bounce, a, b = walker.Bounce(), [160.0, 149.0, 0.0], [105.0, 151.0, 0.0]
    seen = [bounce.seen(n, a if n % 4 else b, 155.0 if n % 2 == 0 else 8.0) for n in range(16)]
    assert seen.count(1) == 1 and seen.index(1) == 6
    assert 2 in seen
    other = walker.Bounce()  # turning round at places far apart is a walk, not a bounce
    assert not any(other.seen(n, [n * 200.0, 0.0, 0.0], 170.0) for n in range(20))
    # life_01_040 sank down a flooded shaft, turning with every step, and lost the point at its foot (AI-494).
    shaft = walker.Bounce()
    assert not any(shaft.seen(n, [30.0 * (n % 2), 0.0, -130.0 * n], 170.0) for n in range(20))


def test_repair_in_a_talk_goes_to_the_whole_job_only_when_something_is_worth_it(monkeypatch):
    s = SimpleNamespace(goal={"id": "prepare_kvatch"}, _shown_menu={
        "kind": "dialogue", "options": [dict(i=7, label="Barter"), dict(i=8, label="Repair")]})
    monkeypatch.setattr(preparation, "active", lambda goal: True)
    monkeypatch.setattr(preparation, "mending", lambda session, sound: ([(19, "Steel Boots")], []))
    assert preparation.asks_smith(s, {"option": 8}) and not preparation.asks_smith(s, {"option": 7})
    monkeypatch.setattr(preparation, "mending", lambda session, sound: ([], [(200, "Steel Cuirass")]))
    assert not preparation.asks_smith(s, {"option": 8})



def test_choosing_barter_does_the_business_and_leaves_unless_there_is_armor_to_buy(monkeypatch):
    s = SimpleNamespace(goal={}, _stash={"hours": 100.0}, cur={"mode": 2}, _shown_menu={
        "kind": "dialogue", "text": ["Emfrid"], "options": [
            dict(i=7, label="Barter"), dict(i=8, label="Rumors")]})
    picked, better = [], []
    screens = iter([{"kind": "dialogue", "text": ["Emfrid"], "options": []}])
    shop = {"kind": "container", "barter": {"your_gold": 438}, "options": [dict(i=14, label="Exit")]}
    monkeypatch.setattr(loot, "_menu", lambda session: next(screens, shop))
    monkeypatch.setattr(skills, "menu_select", lambda session, i: picked.append(i) or dict(
        outcome="clicked", steps=1, frames=1))
    monkeypatch.setattr(market, "unused", lambda session: {"Restore Fatigue": {}})
    monkeypatch.setattr(market.readiness, "report", lambda session, obs: {
        "needs": {"gear": {"missing": {"shield": "Iron Shield"}}}})
    monkeypatch.setattr(market, "sell", lambda session: dict(
        outcome="done", steps=5, frames=5, sold={"Restore Fatigue": 22}, gold_gained=50))
    monkeypatch.setattr(market, "buy", lambda session: dict(
        outcome="looked", steps=3, frames=3, better_than_yours=list(better), your_gold=488))
    monkeypatch.setattr(preparation, "active", lambda goal: True)
    assert preparation.trades(s, {"option": 7}) and not preparation.trades(s, {"option": 8})
    out = market.visit(s, 7)
    assert out["sold"] == {"Restore Fatigue": 22} and picked == [7, 14] and out["steps"] == 10
    # Her stock is seen and she refused the rest: the next Barter just opens the menu.
    s._stash["declined"] = {"Emfrid": ["Restore Fatigue"]}
    assert not preparation.trades(s, {"option": 7})
    s._stash["hours"] = 200.0
    better.append({"item": "Steel Shield", "slot": "shield", "price": 95})
    s.cur["possessions"] = {"items": [dict(id="0000000F", count=200)]}  # 95 is too much of that
    screens = iter([{"kind": "dialogue", "text": ["Emfrid"], "options": []}])
    picked.clear()
    assert market.visit(s, 7)["better_than_yours"] and picked == [7]  # left open to buy it


def test_a_rest_runs_until_the_level_up_menu_and_is_never_cancelled(monkeypatch):
    s = SimpleNamespace(goal={}, cur={"mode": 2}, _shown_menu={
        "kind": "sleep_wait", "options": [dict(i=0, label="Rest"), dict(i=1, label="Cancel")]})
    monkeypatch.setattr(preparation, "active", lambda goal: True)
    assert preparation.starts_wait(s, {"option": 0}) and not preparation.starts_wait(s, {"option": 1})
    screens = iter([{"kind": "sleep_wait"}, {"kind": "sleep_wait"}, {"kind": "level_up"}])
    monkeypatch.setattr(loot, "_menu", lambda session: next(screens))
    picked, steps = [], []
    monkeypatch.setattr(skills, "menu_select", lambda session, i: picked.append(i) or dict(
        outcome="clicked", steps=1, frames=1))
    monkeypatch.setattr(loot._Search, "step", lambda self, *a: steps.append(a[1]))
    assert chores.count_down(s, 0)["outcome"] == "menu_opened"
    assert picked == [0] and steps == ["waiting", "waiting"]


SWORD, OLD_SWORD, GREAVES = "000CA155", "00000C01", "000229A8"


def _worn(worn, *, broken=(), hammers=4, gold=4203):
    """Shara in rt_shara_07: an enchanted sword, plain greaves, and hammers in the pack (AI-551)."""
    gear = {SWORD: ("WEAP", "Northwind", 100.0, True), OLD_SWORD: ("WEAP", "Steel Longsword", 100.0, False),
            GREAVES: ("ARMO", "Steel Greaves", 100.0, False)}
    arms = {SWORD: SimpleNamespace(skill="Blade", rating=15.0, name="Northwind", two_handed=False),
            OLD_SWORD: SimpleNamespace(skill="Blade", rating=9.0, name="Steel Longsword", two_handed=False)}
    items = [dict(id=f, ft=33, count=1, equipped=f not in broken and f != OLD_SWORD) for f in gear]
    return SimpleNamespace(
        apparel=SimpleNamespace(weapons=arms, by_id={}), training=SimpleNamespace(durability=gear),
        commerce={f: {"name": g[1], "base_value": 179} for f, g in gear.items()}, broken_items=set(broken),
        saved_wear=dict(worn), saved_whole=set(gear) - set(worn) - {OLD_SWORD}, goal={},
        cur={"mode": 1, "possessions": {"items": [
            *items, dict(id="0000000C", count=hammers), dict(id="0000000F", count=gold)],
            "items_complete": True}})


def test_hammers_are_for_plain_gear_and_a_smith_for_an_enchanted_sword():
    from vibqa.play import field_repair

    s = _worn({SWORD: 13.0, GREAVES: 95.0})
    assert field_repair.worst(s) == 95  # not 13: she clicked for 18 seconds to find that out
    assert preparation.mending(s) == ([(140, "Northwind")], [])  # though she carries hammers
    assert preparation.mending(_worn({SWORD: 13.0, GREAVES: 95.0}, gold=300)) == ([], [])  # too dear
    assert preparation.enchanted(s) == {"Northwind"}
    assert field_repair.worst(SimpleNamespace(cur={}), 13) == 13  # nothing was read


def test_the_best_sword_in_pieces_is_worth_a_smith():
    s = _worn({GREAVES: 100.0}, broken=[SWORD])
    assert preparation.broken_arm(s) == SWORD and preparation.mending(s)[0] == [(161, "Northwind")]
    assert preparation.broken_arm(_worn({}, broken=[OLD_SWORD])) is None  # she has a better one


def test_what_was_mended_counts_before_the_next_save():
    from vibqa.play import field_repair

    s = _worn({SWORD: 13.0, GREAVES: 40.0})
    field_repair.mended(s, {"Northwind", "Steel Greaves"})
    assert field_repair.worst(s) == 100 and preparation.mending(s) == ([], [])


def test_a_worn_thing_that_no_smith_has_a_price_for_is_left_out():
    """The Bands of the Chosen on her wrists have no name in the price list. rt_life_43 ended on that."""
    s = _worn({SWORD: 13.0, GREAVES: 40.0})
    s.commerce[GREAVES] = {}
    assert preparation.mending(s) == ([(140, "Northwind")], [])


def test_a_smith_near_at_work_is_found():
    row = {"ref": "0x0000BC6E", "base": "0x1", "ft": 35, "pos": [100.0, 0.0, 0.0], "dead": 0, "hostile": 0}
    asleep = {"0000BC6E": None}
    s = SimpleNamespace(cur={"pos": [0.0, 0.0, 0.0], "game_hour": 9.0, "nearby": [row]},
                        name_of=lambda ref, base: "Varel Morvayn", world=SimpleNamespace(
                            providers={"0000BC6E": {"offers": ["Repair service"]}},
                            sells_again=lambda ref, hour: asleep[ref]))
    assert [r["name"] for r in market.smiths(s)] == ["Varel Morvayn"]
    asleep["0000BC6E"] = 8
    assert market.smiths(s) == []


def test_the_card_names_the_nearest_smith():
    s = SimpleNamespace(cur={"cell_id": "0x0001C31A", "pos": [0.0, 0.0, 0.0]}, world=SimpleNamespace(
        smiths=lambda cell, pos: [{"name": "Varel Morvayn", "region": "Anvil"}, {"name": "Rasheda"}]))
    assert market.smith_to_go_to(s) == ("Varel Morvayn", "Anvil")
    s.world.smiths = lambda cell, pos: []
    assert market.smith_to_go_to(s) == market.smith_to_go_to(SimpleNamespace()) == ("Rasheda", "Chorrol")


def test_hammers_are_bought_where_somebody_sells_them_now():
    """rt_shara_16 went after Sabine Laul for five minutes, with Rasheda's shop open next door (AI-605)."""
    walks = {"0002350D": ("Sabine Laul", "Chorrol", 900), "000234FC": ("Rasheda", "Chorrol", 5200),
             "00028F9A": ("Agnete the Pickled", "Skingrad", 96000)}
    opens = {}
    s = SimpleNamespace(
        cur={"cell_id": "0x000235DE", "pos": [0.0, 0.0, 0.0], "game_hour": 10.3}, _stash={"hours": 1300.0},
        shelves=SimpleNamespace(sellers=lambda name, level: {**dict.fromkeys(walks, 1.0), "0000A000": 0.4}),
        world=SimpleNamespace(
            provider_rows=lambda about, cell, pos, limit: [
                {"_provider_ref": r, "name": n, "region": t, "estimated_walk": w}
                for r, (n, t, w) in walks.items() if r in about],
            sells_again=lambda ref, hour: opens.get(ref), serves_again=lambda ref, hour: opens.get(ref)))
    assert market.hammer_shop(s) == ("Sabine Laul", "Chorrol", "")
    market.note_off_duty(s, "0002350D")  # she has just said that she sells nothing
    assert market.hammer_shop(s) == ("Rasheda", "Chorrol", "")
    opens["000234FC"] = 8  # nobody here now: no journey to Skingrad for that
    assert market.hammer_shop(s)[0] == "Sabine Laul"
    s._stash["hours"] += market.IDLE_HOURS
    opens["0002350D"] = 14
    assert market.hammer_shop_text(s) == "Sabine Laul in Chorrol (sells again from 14:00)"
    s.shelves = None
    assert market.hammer_shop(s)[0] == "Sabine Laul"  # without the game's data


def test_food_is_bought_where_she_has_not_just_emptied_the_shelf(monkeypatch):
    """rt_life_48 went to Emfrid four times in ten hours, with another inn in the same town (AI-727)."""
    walks = {"00023504": ("Emfrid", "Chorrol", 900), "00023502": ("Talasma", "Chorrol", 5200),
             "0001D159": ("Ogier Georick", "Chorrol", 100), "00028F8F": ("Erina Jeranus", "Skingrad", 96000)}
    foods = {"Apple", "Bread Loaf", "Carrot", "Corn", "Ham", "Leek"}
    monkeypatch.setattr(market, "mind_food", lambda session: (foods, 28))
    s = SimpleNamespace(
        cur={"cell_id": "0x000235DE", "pos": [0.0, 0.0, 0.0], "game_hour": 10.3}, _stash={"hours": 1300.0},
        shelves=SimpleNamespace(item=str.casefold, sellers=lambda name, level: {
            **{r: 1.0 for r in walks if r != "0001D159"}, **({"0001D159": 1.0} if name == "ham" else {})}),
        world=SimpleNamespace(
            _providers=[SimpleNamespace(ref=int(r, 16), name=n) for r, (n, _, _) in walks.items()],
            provider_rows=lambda about, cell, pos, limit: [
                {"_provider_ref": r, "name": n, "region": t, "estimated_walk": w}
                for r, (n, t, w) in walks.items() if r in about],
            sells_again=lambda ref, hour: None, serves_again=lambda ref, hour: None))
    assert market.food_shop_text(s) == "Emfrid in Chorrol"  # Ogier is nearer, with nothing but ham
    for shop in ("Talasma in Chorrol", "Erina Jeranus in Skingrad", ""):
        market._fed(s)[market.food_shop_text(s).split(" in ")[0]] = 1300.0
        assert market.food_shop_text(s) == shop
    s._stash["hours"] += market.loot.REFILL_HOURS
    assert market.food_shop_text(s) == "Emfrid in Chorrol"
    # For healing potions one kind is reason enough, and it has its own memory of who was asked.
    monkeypatch.setattr(market, "healing_food", lambda session: ({"Ham"}, 5))
    assert market.food_shop_text(s, True) == "Ogier Georick in Chorrol"
    market._looked(s)["Ogier Georick"] = s._stash["hours"]
    assert market.food_shop_text(s, True) == "Emfrid in Chorrol"
    s.shelves = None
    assert market.food_shop_text(s) == ""


@pytest.mark.parametrize("stops, outcome, asked_for", [
    ([1.85, 12.85], "waited", [15, 11]), ([1.85, 1.85, 1.85], "cut_short", [15, 11, 11])])
def test_a_wait_that_the_game_cuts_short_goes_on(monkeypatch, stops, outcome, asked_for):
    """AI-695: rt_shara_47 asked for 15 hours, got four, and was told it had been 15."""
    s = SimpleNamespace(cur={"mode": 1, "game_hour": 21.85})
    asked, ends = [], iter(stops)

    def step(self, action, kind, frames=6):
        s.cur = {"mode": 2, "game_hour": s.cur["game_hour"]} if kind == "wait_open" else {
            "mode": 1, "game_hour": next(ends)}

    monkeypatch.setattr(loot._Search, "step", step)
    monkeypatch.setattr(loot, "_menu", lambda session: {
        "kind": "sleep_wait", "options": [dict(i=0, label="Wait"), dict(i=1, label="Cancel")]})
    monkeypatch.setattr(skills, "_hostiles", lambda *a: [])
    monkeypatch.setattr(skills, "set_hours", lambda session, n: asked.append(n) or dict(
        outcome="set", steps=1, frames=1))
    monkeypatch.setattr(skills, "menu_select", lambda session, i: dict(outcome="clicked", steps=1, frames=1))
    out = chores.wait_until(s, 12)
    assert (out["outcome"], asked) == (outcome, asked_for) and out["game_hour"] == stops[-1]


def test_what_a_quest_still_wants_is_pointed_out_on_the_shelf(monkeypatch):
    """Urzara asked Nilphas for the forge she had, while the bedroom she lacked lay in the same list."""
    s = _session((IRON, True))
    _shop(monkeypatch, s, [["Battlehorn Bedroom", "Fur Shield"], ["Iron Shield"]])
    monkeypatch.setattr(market.quest_things, "named", lambda s, n: n == "battlehorn bedroom" and "Castle")
    out = market.buy(s, "Dwemer Forge")
    assert out["outcome"] == "not_for_sale" and out["for_your_quests_they_have"] == ["Battlehorn Bedroom"]
