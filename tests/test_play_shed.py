"""Putting weight down when a Burden pins her in a fight, and taking it back (AI-504)."""

from types import SimpleNamespace

import pytest

from vibqa.play import loot, shed, skills

AXE, KATANA, BOOTS, WORN, BOOK, STAFF = "00035E6E", "000977C9", "00000B01", "00000B02", "00000B03", "00000B04"
NAMES = {AXE: "Steel War Axe", KATANA: "Akaviri Katana", BOOTS: "Leather Boots", WORN: "Silver Shortsword",
         BOOK: "Commentaries", STAFF: "Staff of Lightning"}
WEIGHTS = {AXE: 16.0, KATANA: 20.0, BOOTS: 3.0, WORN: 12.0, BOOK: 1.0, STAFF: 30.0}


def _her(carried=291.0, effects=(), **more):
    rating = {AXE: 14.0, KATANA: 17.0, WORN: 12.0, STAFF: 1.0}
    items = [dict(id=f"0x{f}", count=1, equipped=f == WORN) for f in NAMES]
    return SimpleNamespace(
        weights=WEIGHTS, name_of=lambda ref, base: NAMES.get(base),
        staffs={STAFF: SimpleNamespace(form=STAFF, shots=10, damage=20, name="Staff of Lightning")},
        apparel=SimpleNamespace(
            weapons={f: SimpleNamespace(rating=r) for f, r in rating.items()}, by_id={BOOTS: 1}),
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
    s = _her()
    assert [r[2] for r in shed.choose(s, s.cur, need)] == dropped


def test_she_is_over_the_limit_only_when_the_game_says_so():
    assert shed.over(_her(291.0).cur) == pytest.approx(11.0, abs=0.2) and shed.over(_her(280.0).cur) == 0.0


def _bag(monkeypatch, s):
    done = []
    run = SimpleNamespace(steps=0, frames=0, step=lambda action, kind, frames=6: done.append(kind),
                          show=lambda name, tab: {"i": name}, close=lambda: done.append("close"))
    monkeypatch.setattr(loot, "_Search", lambda session: run)
    monkeypatch.setattr(loot, "belongings_counts", lambda session: {
        i["id"][2:]: i["count"] for i in session.cur["possessions"]["items"]})
    return run, done


def test_she_puts_it_down_and_remembers_where(monkeypatch):
    s = _her()
    _, done = _bag(monkeypatch, s)

    def select(session, i, drop=False):
        assert drop
        items = session.cur["possessions"]["items"]
        items[:] = [x for x in items if NAMES[x["id"][2:]] != i]
        return {"steps": 1, "frames": 6, "outcome": "clicked"}

    monkeypatch.setattr(skills, "menu_select", select)
    assert shed.put_down(s) == (["Steel War Axe"], 1, 6)
    assert s._put_down == [{"form": AXE, "name": "Steel War Axe", "cell": "0x1"}] and done[-1] == "close"


@pytest.mark.parametrize("burden, foe, carried, got", [
    (0, False, 250.0, ["Steel War Axe"]),
    (3, False, 250.0, ["Steel War Axe"]),  # waited out
    (0, True, 250.0, []),
    (0, False, 285.0, []),  # still over the limit
])
def test_she_takes_it_back_once_the_burden_is_gone(monkeypatch, burden, foe, carried, got):
    left = {"n": burden}
    s = _her(carried, effects=[dict(code="BRDN", active=True, remaining_s=burden)] if burden else ())
    s._put_down = [{"form": AXE, "name": "Steel War Axe", "cell": "0x1"},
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
    assert len(s._put_down) == 2 - len(got)


@pytest.mark.parametrize("carried, gone", [(290.0, ["Leather Boots"]), (270.0, [])])
def test_what_better_armor_replaced_is_left_only_when_it_is_too_much(monkeypatch, carried, gone):
    """AI-508. She does not come back for it."""
    s = _her(carried)
    _bag(monkeypatch, s)

    def select(session, i, drop=False):
        items = session.cur["possessions"]["items"]
        items[:] = [x for x in items if NAMES[x["id"][2:]] != i]
        return {"steps": 1, "frames": 6, "outcome": "clicked"}

    monkeypatch.setattr(skills, "menu_select", select)
    assert shed.let_go(s, ["Leather Boots"]) == gone and not getattr(s, "_put_down", [])
