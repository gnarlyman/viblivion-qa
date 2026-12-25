"""A shop in few decisions: mend, wear, look through the whole stock (AI-364). All from nat_01_zn."""

from types import SimpleNamespace

import pytest

from vibqa.play import care, chores, loot, market, preparation, protocol, skills, v3
from vibqa.play.session import PlaySession


def _piece(name, base, mask=1 << 13, heavy=True):
    return SimpleNamespace(name=name, base=base, mask=mask, heavy=heavy, slots=lambda: ["shield"])


IRON, FUR, STEEL = "000352C1", "00025056", "00023923"
PIECES = {IRON: _piece("Iron Shield", 7.0), FUR: _piece("Fur Shield", 4.0, heavy=False),
          STEEL: _piece("Steel Shield", 9.0)}


def _session(*items, broken=()):
    return SimpleNamespace(
        apparel=SimpleNamespace(by_id=PIECES, weapons={}, by_name={
            x.name.casefold(): [x] for x in PIECES.values()}),
        broken_items=set(broken), name_of=lambda ref, fid: PIECES[fid].name if fid in PIECES else fid,
        cur={"mode": 2, "possessions": {"items": [dict(id=i, count=1, equipped=e) for i, e in items]}})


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
    assert market.buy(s, "Daedric Shield")["outcome"] == "not_for_sale"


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
    for bad in (dict(menu=None), dict(count=5), dict(item=""), dict(item="x", count=0)):
        with pytest.raises(protocol.ActionError):
            reply(**bad)


def test_running_to_and_fro_past_a_point_is_noticed():
    bounce, a, b = skills._Bounce(), [160.0, 149.0, 0.0], [105.0, 151.0, 0.0]
    seen = [bounce.seen(n, a if n % 4 else b, 155.0 if n % 2 == 0 else 8.0) for n in range(16)]
    assert seen.count(1) == 1 and seen.index(1) == 6
    assert 2 in seen
    other = skills._Bounce()  # turning round at places far apart is a walk, not a bounce
    assert not any(other.seen(n, [n * 200.0, 0.0, 0.0], 170.0) for n in range(20))
    # life_01_040 sank down a flooded shaft, turning with every step, and lost the point at its foot (AI-494).
    shaft = skills._Bounce()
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
