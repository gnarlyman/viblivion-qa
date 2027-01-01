"""Putting weight down when a Burden pins her in a fight, and taking it back (AI-504)."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from vibqa.play import apparel, chores, loot, shed, skills, staffs
from vibqa.play import protocol as P
from vibqa.play.ui import holdings
from vibqa.play.ui.memory import ui_memory

AXE, KATANA, BOOTS, WORN, BOOK, STAFF = "00035E6E", "000977C9", "00000B01", "00000B02", "00000B03", "00000B04"
NAMES = {AXE: "Steel War Axe", KATANA: "Akaviri Katana", BOOTS: "Leather Boots", WORN: "Silver Shortsword",
         BOOK: "Commentaries", STAFF: "Staff of Lightning"}
WEIGHTS = {AXE: 16.0, KATANA: 20.0, BOOTS: 3.0, WORN: 12.0, BOOK: 1.0, STAFF: 30.0}


def _her(carried=291.0, effects=(), **more):
    arms = {f: apparel.Weapon(NAMES[f], skill, False, hit, 1.0, 100, WEIGHTS[f], False) for f, skill, hit in (
        (AXE, "Blunt", 14), (KATANA, "Blade", 17), (WORN, "Blade", 12), (STAFF, "Staff", 1))}
    boots = apparel.Piece(NAMES[BOOTS], 1 << 5, 2.0, WEIGHTS[BOOTS], False)
    items = [dict(id=f"0x{f}", count=1, equipped=f == WORN) for f in NAMES]
    return SimpleNamespace(
        weights=WEIGHTS, name_of=lambda ref, base: NAMES.get(base),
        staffs={STAFF: staffs.Staff(STAFF, "Staff of Lightning", 20, "shock", 0, 10)},
        apparel=apparel.Catalog({BOOTS: boots}, arms),
        cur={"mode": 1, "cell_id": "0x1", "possessions": {
            "items": items, "carry_weight": carried, "carry_capacity": 280.0, "effects": list(effects)}},
        **more)


@pytest.mark.parametrize("need, dropped", [
    (2.0, ["Leather Boots"]),  # the lightest that is enough
    (10.9, ["Steel War Axe"]),  # onward_try against Gable, after his first hit
    (18.0, ["Steel War Axe", "Leather Boots"]),  # the best weapon goes last
    (20.0, ["Akaviri Katana"]),
    (37.0, ["Steel War Axe", "Leather Boots", "Akaviri Katana"]),
    (60.0, []),  # it would not free her: keep it all
])
def test_what_she_lets_go(need, dropped):
    s = _her(commerce={f: {"base_value": 0} for f in (AXE, KATANA, BOOTS, WORN, STAFF)})
    assert [r[2] for r in shed.choose(s, s.cur, need)] == dropped


def test_she_is_over_the_limit_only_when_the_game_says_so():
    assert shed.over(_her(291.0).cur) == pytest.approx(11.0, abs=0.2) and shed.over(_her(280.0).cur) == 0.0


def _bag(monkeypatch, s):
    """Her pack as the open menu lists it. A row goes by its name."""
    done = []
    s.cur["top_menu"] = 1002
    s.cur["possessions"]["items_complete"] = True

    def menu():
        return {"kind": "inventory", "options": [
            {"i": NAMES[i["id"][2:]], "label": NAMES[i["id"][2:]], "equipped": i.get("equipped"),
             "stats": {"count": i["count"]}} for i in s.cur["possessions"]["items"]]}

    run = SimpleNamespace(s=s, steps=0, frames=0, step=lambda action, kind, frames=6: done.append(kind),
                          menu=menu, bring_up=lambda test: "absent", pick=lambda i: "clicked",
                          past=lambda menu: False, close=lambda: done.append("close"))
    monkeypatch.setattr(loot, "_Search", lambda session: run)
    monkeypatch.setattr(loot, "belongings_counts", lambda session: {
        i["id"][2:]: i["count"] for i in session.cur["possessions"]["items"]})
    return run, done


def test_she_puts_it_down_and_remembers_where(monkeypatch):
    s = _her(commerce={f: {"base_value": 0} for f in (AXE, KATANA, BOOTS, WORN, STAFF)})
    _, done = _bag(monkeypatch, s)

    def select(session, i, drop=False):
        assert drop
        items = session.cur["possessions"]["items"]
        items[:] = [x for x in items if NAMES[x["id"][2:]] != i]
        return {"steps": 1, "frames": 6, "outcome": "clicked"}

    monkeypatch.setattr(skills, "menu_select", select)
    assert shed.put_down(s) == (["Steel War Axe"], 1, 6)
    assert ui_memory(s).put_down == [{"form": AXE, "name": "Steel War Axe", "cell": "0x1"}]
    assert done[-1] == "close"


@pytest.mark.parametrize("burden, foe, carried, got", [
    (0, False, 250.0, ["Steel War Axe"]),
    (3, False, 250.0, ["Steel War Axe"]),  # waited out
    (0, True, 250.0, []),
    (0, False, 285.0, []),  # still over the limit
])
def test_she_takes_it_back_once_the_burden_is_gone(monkeypatch, burden, foe, carried, got):
    left = {"n": burden}
    s = _her(carried, effects=[dict(code="BRDN", active=True, remaining_s=burden)] if burden else ())
    ui_memory(s).put_down = [{"form": AXE, "name": "Steel War Axe", "cell": "0x1"},
                   {"form": BOOTS, "name": "Leather Boots", "cell": "0x2"}]
    s.cur["nearby"] = [dict(ref="0xFF000001", base=f"0x{AXE}", ft=33, pos=[80.0, 0.0, 0.0], dist=80.0)]
    s.cur["pos"] = [0.0, 0.0, 0.0]
    run, _ = _bag(monkeypatch, s)

    def step(action, kind, frames=6):
        left["n"] -= 1
        if left["n"] <= 0:
            s.cur["possessions"]["effects"] = []

    run.step, run.pick_up = step, lambda: {"Steel War Axe": 1}
    monkeypatch.setattr(skills, "_hostiles", lambda cur, near: ["foe"] if foe else [])
    monkeypatch.setattr(loot, "_walk_to", lambda session, ref, sneak: None)
    monkeypatch.setattr(skills, "_target_ref", lambda cur: "FF000001")
    assert shed.take_back(s) == got
    assert len(ui_memory(s).put_down) == 2 - len(got)


@pytest.mark.parametrize("carried, gone", [(290.0, ["Leather Boots"]), (270.0, [])])
def test_what_better_armor_replaced_is_left_only_when_it_is_too_much(monkeypatch, carried, gone):
    """AI-508. She does not come back for it."""
    s = _her(carried)
    _bag(monkeypatch, s)
    _spare_goods(monkeypatch, s, {"Leather Boots"})

    def select(session, i, drop=False):
        items = session.cur["possessions"]["items"]
        items[:] = [x for x in items if NAMES[x["id"][2:]] != i]
        return {"steps": 1, "frames": 6, "outcome": "clicked"}

    monkeypatch.setattr(skills, "menu_select", select)
    assert shed.let_go(s, ["Leather Boots"]) == gone and not ui_memory(s).put_down


def _spare_goods(monkeypatch, s, goods):
    monkeypatch.setattr(holdings, "leaving", lambda pack: [
        (replace(r, role="sell"), pack.name(r), False) for r in pack.rows
        if pack.name(r) in goods and not r.stack.worn])
    s.commerce = {AXE: {"base_value": 35}, KATANA: {"base_value": 900}, BOOTS: {"base_value": 6}}


@pytest.mark.parametrize("over, stack, gone", [
    (2.0, 1, {"Leather Boots": 1}),  # the least gold for the weight she is over
    (12.0, 1, {"Steel War Axe": 1}),  # the boots are kept: the axe alone is enough
    (8.0, 5, {"Leather Boots": 3}),  # of a pile only as many as it takes
    (60.0, 1, None),  # not enough: nothing is thrown away for it
])
def test_she_drops_what_is_worth_least_until_she_can_walk(monkeypatch, over, stack, gone):
    """AI-529: 75 decisions for this, page by page, with the best things let go first."""
    s = _her(280.0 + over)
    items = s.cur["possessions"]["items"]
    next(i for i in items if i["id"][2:] == BOOTS)["count"] = stack
    _bag(monkeypatch, s)
    _spare_goods(monkeypatch, s, {"Leather Boots": {"count": stack}, "Steel War Axe": {"count": 1}})

    def select(session, i, drop=False):
        row = next(x for x in items if NAMES[x["id"][2:]] == i)
        row["count"] -= 1
        s.cur["possessions"]["carry_weight"] -= WEIGHTS[row["id"][2:]]
        if not row["count"]:
            items.remove(row)
        return {"steps": 1, "frames": 6, "outcome": "clicked"}

    monkeypatch.setattr(skills, "menu_select", select)
    monkeypatch.setattr(loot, "_menu", lambda session: {})
    out = shed.lighten(s)
    assert out["outcome"] == ("lightened" if gone else "not_enough") and out.get("dropped") == gone


def test_what_goes_when_her_spare_gear_is_not_enough_to_walk():
    """rt_shara_04: 81 over with the Ring of Burden in the well, and all her spare gear was one short.
    rt_shara_05 then threw away 25 kinds of plants, one by one, for two minutes."""
    names = {**NAMES, "0000000C": "Repair Hammer", "00084471": "Fly Amanita Cap", "0001EBFE": "Ectoplasm",
             "0006E311": "Apprentice Calcinator", "0001057D": "Novice Calcinator",
             "00010604": "Novice Alembic", "000105E3": "Novice Mortar & Pestle"}
    more = [(27, 13, 1.0), (25, 20, 0.1), (25, 3, 0.2), (19, 1, 5.25), (19, 1, 5.0), (19, 1, 7.0),
            (19, 1, 1.0)]
    ids = [f for f in names if f not in NAMES]
    s = _her()
    s.name_of = lambda ref, base: names.get(base)
    s.weights = {**WEIGHTS, **{f: w for f, (_, _, w) in zip(ids, more, strict=True)}}
    s.cur["possessions"]["items_complete"] = True
    s.cur["possessions"]["items"] += [
        dict(id=f"0x{f}", ft=ft, count=n) for f, (ft, n, _) in zip(ids, more, strict=True)]
    gear, hammers = [(1, "Steel War Axe"), (1, "Leather Boots")], (13 - chores.KEEP_HAMMERS, "Repair Hammer")

    def gone(need):
        return sorted(row[:2] for row in shed.least(s, s.cur, need))

    worse = (1, "Novice Calcinator")  # she has a better one, so it goes before any gear
    assert gone(4.5) == [worse] and gone(18.5) == sorted([worse, gear[0]])
    assert gone(24.0) == sorted([*gear, worse])
    assert gone(33.0) == sorted([*gear, worse, (9, "Repair Hammer")])
    assert gone(35.5) == sorted([*gear, worse, hammers, (15, "Fly Amanita Cap")])
    assert (1, "Apprentice Calcinator") in gone(41.0) and (3, "Ectoplasm") not in gone(41.0)  # no trifles
    assert (1, "Novice Mortar & Pestle") not in gone(48.0) and gone(60.0) == []


def test_a_heavy_thing_that_nothing_asks_for_any_more_is_left(monkeypatch):
    """AI-539: "Oh, just drop it anywhere", said Deetsan of the Ring of Burden."""
    from vibqa.play import errands

    ring, wanted = "0002E5AC", {"Ring of Burden"}
    s = _her(280.0)
    s.weights = {**WEIGHTS, ring: 150.0}
    s.name_of = lambda ref, base: {**NAMES, ring: "Ring of Burden"}.get(base)
    s.apparel.by_id[ring] = apparel.Piece("Ring of Burden", 1 << 6, 0.0, 150.0, True)
    s.cur["possessions"]["items"].append(dict(id=f"0x{ring}", count=1))
    monkeypatch.setattr(errands, "at_stake", lambda session: wanted)
    assert shed.ballast(s, s.cur) == [] and shed.lighten(s)["outcome"] == "not_over_encumbered"
    wanted.clear()
    assert [row[1] for row in shed.ballast(s, s.cur)] == ["Ring of Burden"]
    assert [row[1] for row in shed.least(s, s.cur, 2.5)] == ["Ring of Burden"]  # before any gear
    s.commerce = {ring: {"base_value": 400}}
    assert shed.ballast(s, s.cur) == []  # worth the way to a shop


def test_what_a_quest_speaks_of_stays_also_when_the_quest_has_just_moved_on(monkeypatch):
    """AI-530: the Ring of Burden for Falcar."""
    from vibqa.play import errands, quest_log

    s = _her(goods_names=["Steel War Axe", "Leather Boots"], _stash=None)
    said = {"Recommendation": "I need to retrieve a Steel War Axe for Falcar."}
    monkeypatch.setattr(quest_log, "current", lambda session, moved_on=False: said if moved_on else {})
    assert errands.at_stake(s) == {"Steel War Axe"}
    assert "Steel War Axe" not in [r[2] for r in shed.spare(s, s.cur)]


def test_in_a_fight_a_second_piece_of_what_she_wears_goes_too(monkeypatch):
    """AI-690: rt_shara_46 stood still for 200 seconds of a fight, her Strength drained, a spare cuirass of
    the same name as the worn one in her pack."""
    s = _her(283.0)
    spare = "00000B09"
    monkeypatch.setitem(NAMES, spare, NAMES[WORN])
    monkeypatch.setitem(WEIGHTS, spare, 12.0)
    s.apparel.weapons[spare] = s.apparel.weapons[WORN]
    items = s.cur["possessions"]["items"]
    items[:] = [i for i in items if i["id"][2:] == WORN] + [dict(id=f"0x{spare}", count=1, equipped=False)]
    assert shed.choose(s, s.cur, 3.0) == []
    _bag(monkeypatch, s)
    _spare_goods(monkeypatch, s, {NAMES[WORN]: {"count": 1}})
    monkeypatch.setattr(loot, "_menu", lambda session: {})

    def select(session, i, drop=False):
        items.pop()
        return {"steps": 1, "frames": 6, "outcome": "clicked"}

    monkeypatch.setattr(skills, "menu_select", select)
    assert shed.put_down(s)[0] == [NAMES[WORN]]
    assert ui_memory(s).put_down == [{"form": spare, "name": NAMES[WORN], "cell": "0x1"}]


def test_what_would_pin_her_again_stays_where_it_is(monkeypatch):
    s = _her(270.0)  # room for 10, the axe weighs 16
    ui_memory(s).put_down = [{"form": AXE, "name": "Steel War Axe", "cell": "0x1"}]
    s.cur["nearby"] = [dict(ref="0xFF000001", base=f"0x{AXE}", ft=33, pos=[80.0, 0.0, 0.0], dist=80.0)]
    s.cur["pos"] = [0.0, 0.0, 0.0]
    _bag(monkeypatch, s)
    monkeypatch.setattr(skills, "_hostiles", lambda cur, near: [])
    assert shed.take_back(s) == [] and ui_memory(s).put_down


@pytest.mark.parametrize("what, lets, outcome, gone", [
    ("staff of lightning", True, "done", ["Staff of Lightning"]),
    ("War Axe", True, "done", ["Steel War Axe"]),
    ("Staff of Lightning", False, "kept", []),  # a quest still wants it in her pack
    ("Silver Shortsword", True, "done", ["Silver Shortsword"]),  # in her hand: taken off first
    ("Skeleton Key", True, "not_carried", [])])
def test_one_thing_is_put_down_by_its_name(monkeypatch, what, lets, outcome, gone):
    """AI-796: "drop the staff at the altar", said the plan for hours, and there was no step for it."""
    s = _her(100.0)
    run, done = _bag(monkeypatch, s)
    items = s.cur["possessions"]["items"]
    monkeypatch.setattr(loot, "_menu", lambda session: {})

    def take_off(names):
        for i in items:
            i["equipped"] = i["equipped"] and NAMES[i["id"][2:]] not in names
        return names

    run.take_off = take_off
    left = []

    def select(session, i, drop=False):
        assert drop
        if lets:
            left.append(i)
            items[:] = [x for x in items if NAMES[x["id"][2:]] != i]
        return {"steps": 1, "frames": 6, "outcome": "clicked"}

    monkeypatch.setattr(skills, "menu_select", select)
    out = shed.lay_down(s, what)
    assert out["outcome"] == outcome and left == gone
    assert not ui_memory(s).put_down  # she does not mean to come back for it
    # Nor does a search of the room pick it up again. Elsewhere it is loot like any other.
    down = loot.laid_down(s)
    assert len(down) == len(gone)
    monkeypatch.setattr(loot, "wanted", lambda *a: True)
    for base, cell in down.items():
        row = dict(type="WEAP", base=base, ref="FF000001")
        assert not loot._loose(s, row, None)
        s.cur["cell_id"] = cell + "9"
        assert loot._loose(s, row, None)
    assert not done or done[-1] == "close"


def test_the_name_of_a_thing_goes_with_drop():
    from vibqa.play import protocol as P
    from vibqa.play import v3

    assert v3._KEYS_V3["drop"] == {"type": True, "option": False, "item": False}
    assert P.FORM_TYPES[33] == "WEAP"


RING, POTION = "0002CDC6", "00000B05"


def _dressed(monkeypatch, refuses=False):
    names = {RING: "Dreamworld Amulet", POTION: "Dreamworld Potion", KATANA: "Akaviri Katana"}
    kinds = {RING: "CLOT", POTION: "ALCH", KATANA: "WEAP"}
    ft = {name: number for number, name in P.FORM_TYPES.items()}
    s = SimpleNamespace(name_of=lambda ref, base: names.get(base), cur={"mode": 1, "possessions": {"items": [
        dict(id=f"0x{f}", ft=ft[kinds[f]], count=1, equipped=f == KATANA) for f in names]}})
    asked = []

    def wear(gear, blunt=False):
        asked.append((gear, blunt))
        return [] if refuses else gear

    monkeypatch.setattr(loot, "_Search", lambda session: SimpleNamespace(steps=3, frames=30, wear=wear))
    return s, asked


@pytest.mark.parametrize("what, outcome, asked", [
    ("Dreamworld Amulet", "done", [(["Dreamworld Amulet"], True)]),
    ("the dreamworld amulet", "done", [(["Dreamworld Amulet"], True)]),
    ("Dreamworld", "done", [(["Dreamworld Amulet"], True)]),  # not the potion
    ("Akaviri Katana", "not_needed", []),
    ("Dreamworld Potion", "not_carried", []),
    ("Amulet of Kings", "not_carried", []),
])
def test_she_puts_on_what_the_plan_names(monkeypatch, what, outcome, asked):
    """AI-843: a quest wanted an amulet worn, five plans said so, and there was no step for it."""
    s, clicks = _dressed(monkeypatch)
    out = shed.put_on(s, what)
    assert out["outcome"] == outcome and clicks == asked
    assert out.get("put_on") == (["Dreamworld Amulet"] if outcome == "done" else None)


def test_what_the_game_does_not_put_on_is_no_success(monkeypatch):
    s, _ = _dressed(monkeypatch, refuses=True)
    out = shed.put_on(s, "Dreamworld Amulet")
    assert out["outcome"] == "not_put_on" and "put_on" not in out


def test_wear_is_a_step_for_every_planner():
    from vibqa.play import v3
    from vibqa.rt_play import minds, pilot

    step = {"action": {"type": "wear", "item": " Dreamworld Amulet "}, "why": "", "note": ""}
    assert v3.validate_reply_v3(step, clean=True)["action"] == {"type": "wear", "item": "Dreamworld Amulet"}
    on = {"type": "cast", "item": "Stark Reality", "ref": "0001C133"}
    assert v3.validate_reply_v3({**step, "action": on}, clean=True, nearby_refs={"0001C133"})["action"] == on
    for bad in ({"type": "wear"}, {"type": "wear", "item": ""}, {"type": "wear", "item": 7}):
        with pytest.raises(P.ActionError):
            v3.validate_reply_v3({**step, "action": bad}, clean=True)
    with pytest.raises(P.ActionError):
        v3.validate_reply_v3(step, clean=True, menu_kind="dialogue")
    assert "wear" in minds.STEPS and '`wear {"item"}`' in minds.PLANNER
    shapes = minds.closed_plan()["properties"]["steps"]["items"]["properties"]["action"]["anyOf"]
    assert any("wear" in x["properties"]["type"]["enum"] and "item" in x["required"] for x in shapes)
    plan, _, _ = pilot.read_plan({"strategy": "Sleep.", "steps": [
        {"action": {"type": "wear", "item": "Dreamworld Amulet"}, "why": "to dream"}]})
    assert plan.steps[0].action == {"type": "wear", "item": "Dreamworld Amulet"}


MANY, FEW = "FF0042E5", "FF004642"


def _two_brews(monkeypatch, most=999):
    """batch1_knight_090: 87 potions and 7 others, both called Restore Fatigue. The menu asks how many."""
    left, asked, answers = {MANY: 87, FEW: 7}, {}, []
    pack = {"items_complete": True}
    s = SimpleNamespace(cur={"mode": 2, "top_menu": 1002, "possessions": pack},
                        name_of=lambda ref, base: "Restore Fatigue")
    rows = {4: FEW, 5: MANY}

    def tell():
        pack["items"] = [{"id": f, "ft": 40, "count": n} for f, n in left.items() if n]

    tell()

    def menu(session):
        if asked:
            return {"kind": "quantity", "text": ["How Many?", str(left[asked["of"]])],
                    "options": [{"i": 0, "label": "Ok"}, {"i": 1, "label": "Cancel"}]}
        return {"kind": "inventory", "_rows": [(n, "Restore Fatigue") for n in rows], "options": [
            {"i": i, "label": "Restore Fatigue", "stats": {"weight": 0.2, "count": left[f]}}
            for i, f in rows.items()]}

    def select(session, i, drop=False):
        asked.update(of=rows[i])
        return {"steps": 1, "frames": 6, "outcome": "clicked"}

    def quantity(session, count):
        asked["count"] = count
        fits = count <= min(most, left[asked["of"]])
        return {"steps": 1, "frames": 6, "outcome": "set" if fits else "unconfirmed"}

    def pick(self, i):
        if i == 0:
            left[asked["of"]] -= asked.get("count", left[asked["of"]])  # it opens with all of them
            tell()
        answers.append((asked["of"], ("Ok", "Cancel")[i]))
        asked.clear()
        return "clicked"

    monkeypatch.setattr(loot, "_menu", menu)
    monkeypatch.setattr(loot, "belongings_counts", lambda session: dict(left))
    monkeypatch.setattr(loot._Search, "pick", pick)
    monkeypatch.setattr(skills, "menu_select", select)
    monkeypatch.setattr(skills, "set_quantity", quantity)
    return s, left, answers


@pytest.mark.parametrize("form, count", [(MANY, 60), (MANY, 5), (FEW, 7), (FEW, 2)])
def test_of_two_brews_with_one_name_the_right_stack_goes(monkeypatch, form, count):
    s, left, answers = _two_brews(monkeypatch)
    had, down = dict(left), {}
    shed._let_fall(s, loot._Search(s), [(count, "Restore Fatigue", "Alchemy tab", form)], down)
    assert answers == [(form, "Ok")] and down == {"Restore Fatigue": count}
    assert left == {**had, form: had[form] - count}


def test_what_does_not_fall_is_not_clicked_once_for_each_of_it(monkeypatch):
    """AI-875: 87 rounds of the same four clicks with two wraiths in the room."""
    s, left, answers = _two_brews(monkeypatch, most=3)
    down = {}
    shed._let_fall(s, loot._Search(s), [(60, "Restore Fatigue", "Alchemy tab", MANY)], down)
    assert answers == [(MANY, "Cancel")] and not down and left[MANY] == 87


@pytest.mark.parametrize("start, goal, moves, outcome", [
    (87, 5, True, "set"),  # 82 taps: two turns of 32 were the end of it
    (87, 60, True, "set"), (7, 7, True, "set"), (87, 5, False, "unconfirmed")])
def test_the_slider_is_moved_as_long_as_it_comes_nearer(start, goal, moves, outcome):
    def tiles(n):
        return [dict(n="quantity_count_text", s=str(n), v=1), dict(n="quantity_button_okay", tg=1, v=1),
                dict(n="horizontal_scroll_marker", tg=1, v=1, x=1, y=1, w=9, h=9)]

    s = SimpleNamespace(seq=0, opt=SimpleNamespace(width=640, height=480), now=start, turns=0,
                        cur=dict(mode=2, top_menu=1016, cursor=[9, 9], menu_tiles=tiles(start)))

    def step(turn, kind):
        s.turns += 1
        taps = [line for line in turn.lines if "key_down" in line]
        s.now += moves * sum(1 if "0xCD" in line else -1 for line in taps)
        s.cur = dict(s.cur, menu_tiles=tiles(s.now), frames_run=9)
        return s.cur

    s.step = step
    out = skills.set_quantity(s, goal)
    assert out["outcome"] == outcome and s.turns <= 3
    assert outcome != "set" or s.now == goal
