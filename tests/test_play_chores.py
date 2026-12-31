"""AI-364: a batch of potions, or a round of repairs, is one decision."""

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibqa.play import (
    belongings,
    care,
    chores,
    combat_magic,
    leveling,
    loot,
    preparation,
    protocol,
    skills,
    v3,
)
from vibqa.play.ui.memory import ui_memory

ALOE, MANTLE = "Aloe Vera Leaves", "Lady\'s Mantle Leaves"


def _world(monkeypatch, aloe=12, mantle=11, *, keeps=False, broken=False):
    """The inventory, the mortar and its ingredient list. `keeps`: slots stay filled after a potion."""
    fx = [dict(code="REHE", effect="Restore Health", hostile=False, detrimental=False)]
    counts = {"000000A1": aloe, "000000A2": mantle}
    state = {"menu": None, "slots": [None, None], "picking": 0, "made": 0}

    def items():
        rows = [dict(id="000105E3", ft=19, count=1)]
        return rows + [dict(id=f, ft=25, count=n) for f, n in counts.items() if n]

    s = SimpleNamespace(
        magic=SimpleNamespace(ingredients={"000000A1": (ALOE, fx, []), "000000A2": (MANTLE, fx, [])},
                              mortars={"000105E3"}, harvests={}),
        saved_stats={"skills": {"Alchemy": 25}}, seq=0, opt=SimpleNamespace(width=1, height=1),
        cur={"mode": 1, "possessions": {"items": items(), "items_complete": True}})
    names = {ALOE: "000000A1", MANTLE: "000000A2"}

    def rows():
        if state.get("notice"):
            return [state["notice"]]
        if state["menu"] == "inventory":
            if (at := state.get("scrolled")) is not None:  # the tab is open, and the list below the mortar
                return [["Novice Mortar & Pestle", "Scroll down"], ["Apple", "Scroll up", "Scroll down"],
                        ["Turnip", "Scroll up"]][at]
            return ["Alchemy tab", "Novice Mortar & Pestle"]
        if state["menu"] == "item_selection":
            shown = [n for n, f in names.items() if counts[f] and n not in state["slots"]]
            if state.get("cut_off") and not any(state["slots"]):
                shown = [n for n in shown if n not in state["cut_off"]]  # too long until one is in
            return shown + ["Exit"]
        create = ["Create"] if all(state["slots"]) else []
        return [*(x or "Add Ingredient" for x in state["slots"]), *create, "Exit"]

    def menu_of(obs, **kw):
        kind = "generic" if state.get("notice") else state["menu"]
        return {"kind": kind, "options": [dict(i=n, label=x) for n, x in enumerate(rows())]}

    def menu_select(session, i):
        label = rows()[i]
        if state.get("notice"):
            state["notice"] = None
            return {"outcome": "clicked", "steps": 1, "frames": 1}
        if label.startswith("Scroll"):
            state["scrolled"] += 1 if label == "Scroll down" else -1
            return {"outcome": "scrolled", "steps": 1, "frames": 1}
        if state["menu"] == "inventory":
            state["menu"] = "alchemy" if "Mortar" in label else "inventory"
        elif state["menu"] == "item_selection":
            state["slots"][state["picking"]] = None if label == "Exit" else label
            state["menu"] = "alchemy"
        elif label == "Add Ingredient":
            state["picking"], state["menu"] = state["slots"].index(None), "item_selection"
        elif label == "Create" and not broken:
            state["made"] += 1
            state["notice"] = "Ok" if state["made"] == state.get("rank_at") else None
            for n in state["slots"]:
                counts[names[n]] -= 1
            state["slots"] = [n if keeps and counts[names[n]] else None for n in state["slots"]]
            s.cur["possessions"]["items"] = items()
        elif label == "Exit":
            state["menu"] = "inventory"
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    def step(turn, kind):
        if kind == "brew_open":
            s.cur["mode"], state["menu"] = 2, "inventory"
        if kind == "loot_close":
            s.cur["mode"], state["menu"] = 1, None
        return {"frames_run": 1}

    s.step = step
    monkeypatch.setattr(skills, "menu_select", menu_select)
    monkeypatch.setattr(skills, "_hostiles", lambda obs, d: set())
    monkeypatch.setattr(v3, "menu_of", menu_of)
    monkeypatch.setattr("vibqa.play.care.annotate", lambda menu, magic: None)
    monkeypatch.setattr(protocol, "compile_action", lambda action, seq, real=protocol.compile_action: (
        real(action, seq) and None))
    return s, state


@pytest.mark.parametrize("keeps", [True, False])
def test_one_action_brews_the_whole_batch(monkeypatch, keeps):
    s, state = _world(monkeypatch, keeps=keeps)
    out = chores.brew(s)
    assert out["outcome"] == "done" and out["brewed"] == state["made"] == 11  # the scarcer one ran out
    assert out["ingredients_left"] == {ALOE: 1, MANTLE: 0} and out["effects"] == ["Restore Health"]
    assert s.cur["mode"] == 1


@pytest.mark.parametrize("rank_at", [1, 4, 11])
def test_a_new_rank_in_alchemy_does_not_end_the_brewing(monkeypatch, rank_at):
    """AI-748: rt_life_51 stopped at "You are now an Expert of Alchemy" with the mortar open."""
    s, state = _world(monkeypatch)
    state["rank_at"] = rank_at  # the last one comes up when she is about to leave
    out = chores.brew(s)
    assert (out["outcome"], out["brewed"], s.cur["mode"]) == ("done", 11, 1)


@pytest.mark.parametrize("scrolled", [0, 1, 2])
def test_the_mortar_is_found_wherever_the_list_was_left(monkeypatch, scrolled):
    # AI-482: life_01_038 had its mortar above the open part of the list, and was told that it had none.
    s, state = _world(monkeypatch)
    state["scrolled"] = scrolled
    assert chores.brew(s)["brewed"] == 11


@pytest.mark.parametrize("cut_off", [ALOE, MANTLE])
def test_an_ingredient_missing_from_a_long_list_is_added_second(monkeypatch, cut_off):
    # nat_01_z m0: Apple was on the screen, but not among the 160 tiles the shim reports.
    s, state = _world(monkeypatch)
    state["cut_off"] = {cut_off}
    assert chores.brew(s)["brewed"] == 11


def test_a_pair_that_will_not_go_in_is_left_until_she_has_more_or_less_of_it(monkeypatch):
    # AI-797: with 56 kinds in the pack neither Apple nor Corn was in view, and every brew began with them.
    s, state = _world(monkeypatch)
    state["cut_off"] = {ALOE, MANTLE}
    out = chores.brew(s)
    assert (out["outcome"], out["brewed"], s.cur["mode"]) == ("mixture_failed", 0, 1)
    assert "another pair" in out["hint"]
    assert not chores.recipes(s) and chores.brew(s)["outcome"] == "no_batch"
    state["cut_off"] = set()
    s.cur["possessions"]["items"][1]["count"] += 1
    assert chores.brew(s)["brewed"] == 11


def test_the_view_of_a_menu_holds_a_long_list_of_ingredients():
    shim = Path(__file__).parents[1] / "tools" / "vib_shim" / "vib_sdl2_shim.cpp"
    limit = re.search(r"kMenuTilesOut = (\d+);", shim.read_text(encoding="utf-8"))
    assert int(limit[1]) >= 4 * 90 + 20  # four tiles a row, and the frame around the list


def test_a_small_stock_is_not_brewed_away(monkeypatch):
    s, state = _world(monkeypatch, mantle=9)
    out = chores.brew(s)
    assert out["outcome"] == "no_batch" and state["made"] == 0
    # AI-484: what is missing is said first, not what else would go with the larger pile.
    assert f"12 {ALOE} and 9 {MANTLE} (Restore Health). It takes 1 more {MANTLE}." in out["hint"]
    s, _ = _world(monkeypatch, mantle=4)
    assert "Nearest" not in chores.brew(s)["hint"]


def test_another_effect_can_be_asked_for(monkeypatch):
    s, _ = _world(monkeypatch)
    assert chores.brew(s, "fatigue")["outcome"] == "no_batch"
    for wrong in (f"{ALOE} + Apple", f"{ALOE} + {ALOE}", "+"):  # both have to be in it, one each
        assert not chores.recipes(s, wrong)
    assert chores.brew(s, f"{MANTLE} + {ALOE}")["brewed"] == 11


def test_a_create_that_makes_nothing_is_given_up(monkeypatch):
    s, _ = _world(monkeypatch, broken=True)
    out = chores.brew(s)
    assert out["outcome"] == "no_progress" and out["brewed"] == 0 and s.cur["mode"] == 1


def test_brewing_beside_an_enemy_names_the_enemy(monkeypatch):
    """onward_try_019 was told that she had no mortar, and took the map to Chorrol for one (AI-398)."""
    s, state = _world(monkeypatch)
    monkeypatch.setattr(skills, "menu_select",
                        lambda session, i: {"outcome": "clicked", "steps": 1, "frames": 1})
    out = chores.brew(s)
    assert out["outcome"] == "mortar_not_opened" and "is in the pack" in out["hint"]
    s.cur["hud_since"] = ["You cannot create potions when enemies are nearby."]
    out = chores.brew(s)
    assert out["outcome"] == "hostile_near" and "out of your sight" in out["hint"]


def test_brew_and_repair_are_accepted_in_the_game_only():
    def reply(menu=None, **action):
        return v3.validate_reply_v3(dict(action=action, why="w"), clean=True, menu_kind=menu)["action"]

    assert reply(type="brew") == {"type": "brew"} and reply(type="repair") == {"type": "repair"}
    assert reply(type="brew", query="Restore Health")["query"] == "Restore Health"
    for typ in ("brew", "repair", "practice"):
        with pytest.raises(protocol.ActionError):
            reply(menu="inventory", type=typ)


def test_the_smith_mends_the_cheap_pieces_and_the_shield_goes_back_on(monkeypatch):
    """nat_01_zl clicked through this list for 40 turns and mended nothing."""
    prices = {"Iron Shield": [0, 40], "Steel Cuirass": [43, 91], "Iron Gauntlets": [24, 17],
              "Steel Boots": [57, 19], "Longsword": [86, 11], "Club": [20, 1], "Steel Helmet": [92, 5]}
    shop = {"screen": "list", "gold": 90, "item": None}
    s = SimpleNamespace(cur={"mode": 2})
    monkeypatch.setattr(preparation, "mending", lambda session, sound: (
        [(5, "Steel Helmet"), (17, "Iron Gauntlets"), (19, "Steel Boots"), (40, "Iron Shield")],
        [(91, "Steel Cuirass")]))
    monkeypatch.setattr(preparation, "mendable_shield", lambda session: "Iron Shield")

    def menu_of(session):
        if shop["screen"] == "list":
            rows = [dict(i=i, label=n, stats=dict(condition=c, repair_gold=g))
                    for i, (n, (c, g)) in enumerate(prices.items())]
            return {"kind": "item_selection", "repair_service": {"gold": shop["gold"]},
                    "options": [*rows, dict(i=9, label="Exit")]}
        if shop["screen"] == "ask":
            return {"kind": "message", "text": [f"Repair this item for {prices[shop['item']][1]} gold?"],
                    "options": [dict(i=0, label="Yes"), dict(i=1, label="No")]}
        if shop["screen"] == "talk":
            return {"kind": "dialogue", "options": [dict(i=3, label="Goodbye")]}
        return {}

    def menu_select(session, i):
        if shop["screen"] == "list" and i == 9:
            shop["screen"] = "talk"
        elif shop["screen"] == "list":
            shop.update(screen="ask", item=list(prices)[i])
        elif shop["screen"] == "ask":
            assert i == 0
            shop.update(screen="list", gold=shop["gold"] - prices[shop["item"]][1])
            prices[shop["item"]][:] = [100, 0]
        else:
            shop["screen"], s.cur["mode"] = "out", 1
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    monkeypatch.setattr(loot, "_menu", menu_of)
    monkeypatch.setattr(skills, "menu_select", menu_select)
    monkeypatch.setattr(loot._Search, "wear", lambda self, names: names)
    out = chores.smith(s)
    # 90 gold: the shield, then what costs least. Steel Boots would leave 9.
    assert [r["label"] for r in out["repairs"]] == ["Iron Shield", "Steel Helmet", "Iron Gauntlets"]
    assert shop["gold"] == 28 and out["put_on"] == ["Iron Shield"]
    assert out["not_mended"] == {"Steel Cuirass": 91, "Steel Boots": 19}
    monkeypatch.setattr(loot, "_menu", lambda session: {"kind": "item_selection", "options": []})
    assert chores.smith(s)["outcome"] == "no_smith"


def test_healing_plants_are_kept_until_they_can_heal(monkeypatch):
    s, _ = _world(monkeypatch)
    fat, heal, light = (dict(code=c, effect=e, hostile=False, detrimental=False) for c, e in
                        (("REFA", "Restore Fatigue"), ("REHE", "Restore Health"), ("LGHT", "Light")))
    s.magic.ingredients = {"000000A1": (ALOE, [fat, heal], []), "000000A2": ("Fennel Seeds", [fat], []),
                           "000000A3": ("Carrot", [light], []), "000000A4": ("Moss", [light], [])}
    s.cur["possessions"]["items"] += [dict(id=f, ft=25, count=10) for f in ("000000A3", "000000A4")]
    s.saved_stats["skills"]["Alchemy"] = 10
    assert [m[1]["effects"] for m in chores.recipes(s)] == [["Light"], ["Restore Fatigue"]]


def _practice(monkeypatch, *, casts=9, willpower=5, foe_after=None, swallow=()):
    """80 magicka, 18 a cast: four casts an hour, and Restoration rises on cast number `casts`."""
    swallow = list(swallow)
    s = SimpleNamespace(seq=0, saved_stats={"attribute_skill_counts": [{"Willpower": willpower}]},
                        peak_hp=130.0, done=0, gaps=[],
                        cur={"mode": 1, "hp": 130.0, "mp": 80.0, "possessions": {"max_mp": 80.0}})

    def step(turn, kind):
        assert s.pace == protocol.HURRY
        s.cur = dict(s.cur, hud_since=[])
        if kind == "practice_cast_end":
            assert not turn.shot  # the picture is of the cast, not of what is left after it
            s.gaps[-1] += turn.frames
            return s.cur
        assert kind == "practice_cast" and turn.shot and turn.frames == chores.CAST_SHOWN
        s.gaps.append(turn.frames)
        if swallow:
            swallow.pop()
        elif s.cur["mp"] >= 18.0:
            s.done += 1
            s.cur.update(mp=s.cur["mp"] - 18.0)
            if s.done == casts:
                s.cur["hud_since"] = ["Your Restoration skill increased."]
        return s.cur

    def wait_hour(session):
        s.cur = dict(s.cur, mp=80.0)
        return {"outcome": "restored", "steps": 4, "frames": 146}

    s.step = step
    monkeypatch.setattr(preparation, "_heal_selected", lambda session, source: True)
    monkeypatch.setattr(care, "wait_hour", wait_hour)
    monkeypatch.setattr(skills, "_hostiles", lambda obs, d: {"x"} if foe_after == s.done else set())
    return s


def test_practice_casts_and_waits_until_the_skill_rises(monkeypatch):
    out = chores.practice(_practice(monkeypatch))
    assert out["outcome"] == "gained" and out["casts"] == 9 and out["hours"] == 2
    capped = chores.practice(_practice(monkeypatch, casts=999))
    assert capped["outcome"] == "done" and capped["hours"] == chores.PRACTICE_HOURS


def test_practice_that_hardly_raises_the_skill_ends_for_good(monkeypatch):
    # rt_shara_11 cast 229 times for one point of Restoration and 284 times for the next (AI-579).
    monkeypatch.setattr(chores, "PRACTICE_HOURS", 99)
    s = _practice(monkeypatch, casts=229)
    s._stash = {}
    out = chores.practice(s)
    assert (out["outcome"], out["casts"], out["gains"]) == ("too_slow", chores.SLOW, 0)
    assert "trainer" in out["hint"] and s._stash["slow_practice"] == ["Restoration"]
    again = chores.practice(s)
    assert again["outcome"] == "too_slow" and again["casts"] == 0
    # Another skill may still be quick, and a point on the way starts the count again.
    quick = _practice(monkeypatch, casts=chores.SLOW)
    assert chores.practice(quick)["outcome"] == "gained" and not chores.slow(quick)


def test_a_shield_spell_brings_all_of_willpower_in_one_action(monkeypatch):
    # AI-392. shara_after_029 cast her heal 269 times for one gain at Restoration 74, with Alteration at 5.
    s = _practice(monkeypatch, casts=0)
    monkeypatch.setattr(leveling, "will_spell", lambda session: None if getattr(
        session, "_will_spell_failed", False) else ("Protect", "Alteration"))
    monkeypatch.setattr(leveling, "current", lambda session: {
        "attribute_skill_counts": [{"Willpower": 5 + len(session.rises)}]})
    chosen, plain, s.rises = [], s.step, []
    monkeypatch.setattr(combat_magic, "select", lambda session, name: (chosen.append(name) or True, 3, 30))

    def step(turn, kind):
        before = s.done
        plain(turn, kind)
        if s.done > before and s.done % 3 == 0:
            s.rises.append(s.done)
            s.cur["hud_since"] = ["Your Alteration skill increased."]
        return s.cur

    s.step = step
    out = chores.practice(s)
    assert (out["outcome"], out["gains"], out["casts"], out["spell"], out["skill"]) == (
        "gained", 5, 15, "Protect", "Alteration")
    assert chosen == ["Protect"]
    # It is not in the Magic menu: from then on the heal does it, as before.
    monkeypatch.setattr(combat_magic, "select", lambda session, name: (False, 3, 30))
    s = _practice(monkeypatch)
    s.rises = []
    out = chores.practice(s)
    assert out["outcome"] == "gained" and out["skill"] == "Restoration" and s._will_spell_failed


def test_practice_learns_how_long_a_cast_holds_her(monkeypatch):
    # 150 frames for each cast were more than it needs, and practice took 23 percent of the playing time.
    s = _practice(monkeypatch, casts=30)
    plain, since = s.step, [999]

    def step(turn, kind):
        if kind == "practice_cast_end":
            since[0] += turn.frames
            return plain(turn, kind)
        if since[0] < 118 and s.done:  # still in the animation of the cast before: the press is lost
            s.gaps.append(turn.frames)
            since[0] += turn.frames
            s.cur = dict(s.cur, hud_since=[])
            return s.cur
        since[0] = turn.frames
        return plain(turn, kind)

    s.step = step
    out = chores.practice(s)
    assert out["outcome"] == "gained" and out["casts"] == 30
    assert s.gaps[0] == chores.CAST_FRAMES and s.gaps[-1] == 120 and s.gaps.count(120) > 20


def test_a_cast_that_costs_next_to_nothing_is_a_cast(monkeypatch):
    # shara_after_028: five magicka a cast, and nearly all of it back before the next one.
    s = _practice(monkeypatch, casts=60)

    def step(turn, kind):
        s.cur = dict(s.cur, hud_since=[])
        if kind == "practice_cast_end":
            s.gaps[-1] += turn.frames
            s.cur.update(mp=min(80.0, s.cur["mp"] + (4.9 if s.done % 2 else 4.0)))
        else:
            s.gaps.append(turn.frames)
            s.done += 1
            s.cur.update(mp=s.cur["mp"] - 5.0)
            if s.done == 60:
                s.cur["hud_since"] = ["Your Restoration skill increased."]
        return s.cur

    s.step = step
    out = chores.practice(s)
    assert out["outcome"] == "gained" and out["casts"] == 60 and not out["hours"]
    assert set(s.gaps) == {chores.CAST_FRAMES}


def test_too_little_magicka_is_no_lost_press(monkeypatch):
    s = _practice(monkeypatch, casts=12)
    plain = s.step

    def step(turn, kind):
        poor = kind == "practice_cast" and s.cur["mp"] < 18.0
        obs = plain(turn, kind)
        if kind == "practice_cast_end":
            s.cur.update(mp=s.cur["mp"] + 4.0)
        elif poor:
            s.cur["hud_since"] = ["You don't have enough Magicka"]
        return obs

    s.step = step
    out = chores.practice(s)
    assert out["outcome"] == "gained" and out["casts"] == 12 and set(s.gaps) == {chores.CAST_FRAMES}


def test_practice_stops_when_the_level_has_no_room_or_a_foe_comes(monkeypatch):
    full = chores.practice(_practice(monkeypatch, willpower=10))
    assert full["outcome"] == "level_full" and not full["casts"]
    assert chores.practice(_practice(monkeypatch, foe_after=2))["outcome"] == "hostile_near"


def test_practice_cut_short_by_an_enemy_out_of_sight_waits_until_the_place_is_cleared(monkeypatch):
    # life_01_013 walked back to Chorrol from Crumbling Mine with two of its bandits alive.
    s = _practice(monkeypatch)
    s.cur["cell_id"] = "0x00000A01"
    blocked = {"outcome": "wait_blocked", "steps": 2, "frames": 30, "hint": "Move away first."}
    monkeypatch.setattr(care, "wait_hour", lambda session: blocked)
    assert not chores.restless(s, s.cur)
    out = chores.practice(s)
    assert out["outcome"] == "wait_blocked" and out["hint"] == chores.RESTLESS and out["casts"] == 4
    assert chores.restless(s, s.cur) and not chores.restless(s, {"cell_id": "0x00000A02"})
    assert not chores.restless(s, {})


def test_practice_tries_again_when_the_first_input_after_a_load_is_swallowed(monkeypatch):
    assert chores.practice(_practice(monkeypatch, swallow=[1]))["outcome"] == "gained"
    assert chores.practice(_practice(monkeypatch, swallow=[1] * 9))["outcome"] == "cast_failed"


@pytest.mark.parametrize("action,module,name", [
    ({"type": "loot"}, "loot", "loot"), ({"type": "brew"}, "chores", "brew"),
    ({"type": "repair"}, "chores", "repair"), ({"type": "practice"}, "chores", "practice"),
    ({"type": "stash", "direction": "test"}, "stash", "transfer"),
    ({"type": "sell"}, "market", "sell"), ({"type": "spar", "ref": "00000A01"}, "chores", "spar"),
])
def test_every_chore_the_player_can_ask_for_is_carried_out(monkeypatch, action, module, name):
    # nat_01_f: `stash` was offered and accepted, but nothing ran it, and the session crashed.
    from vibqa.play import session as S

    monkeypatch.setattr(S.preparation, "refusal", lambda s, a: None)
    monkeypatch.setattr(S.preparation, "unsafe_deposit", lambda s, a: None)
    monkeypatch.setattr(getattr(S, module), name, lambda *a: {"outcome": "ran"})
    s = S.PlaySession.__new__(S.PlaySession)
    s.new_game, s.goal, s._progress_event, s.cur = True, {}, None, {}
    assert s._skill_for(action)()["outcome"] == "ran"


def _spar(monkeypatch, *, blow=2.0, rises_at=9, foes=1):
    """A rat that bites every second step. Block rises on step `rises_at`."""
    rat = dict(ref="0x00000A01", base="0x000000C1", ft=36, pos=[0.0, 120.0, 0.0], dead=0, hostile=1,
               hp_base=20.0)
    s = SimpleNamespace(seq=0, turns=[], cur=dict(
        mode=1, hp=130.0, pos=[0.0, 0.0, 0.0], rot=[0.0, 0.0], body={"weapon_out": 1}, hud_since=[],
        possessions={"max_hp": 130.0},
        nearby=[rat, *(dict(rat, ref=f"0x00000A1{n}") for n in range(foes - 1))]))

    def step(turn, kind):
        s.turns.append((kind, turn))
        s.cur = dict(s.cur, hud_since=[], frames_run=turn.frames)
        if kind == "spar_block":
            n = len(s.turns)
            s.cur["hp"] -= blow if n % 2 == 0 else 0.0
            if n == rises_at:
                s.cur["hud_since"] = ["Your Block skill increased."]
        return s.cur

    s.step = step
    return s


def test_spar_holds_the_shield_and_never_strikes_until_block_rises(monkeypatch):
    s = _spar(monkeypatch)
    out = chores.spar(s, "00000A01")
    assert out["outcome"] == "gained" and out["skill"] == "Block"
    blocks = [t for k, t in s.turns if k == "spar_block"]
    assert all(t.keep_buttons == 2 for t in blocks)
    assert not any("mouse_button 0" in ln for _, t in s.turns for ln in t.lines)  # no blow struck
    assert s.turns[-1][1].lines == ["0 mouse_button 1 up"]


@pytest.mark.parametrize("case,outcome", [
    (dict(blow=30.0), "hits_too_hard"), (dict(blow=14.0, rises_at=999), "health_low"),
    (dict(foes=2), "second_foe")])
def test_spar_stops_when_it_gets_dangerous(monkeypatch, case, outcome):
    assert chores.spar(_spar(monkeypatch, **case), "00000A01")["outcome"] == outcome


def test_only_a_single_weak_foe_is_offered_for_sparring(monkeypatch):
    s = _spar(monkeypatch)
    assert chores.spar_foe(s.cur)["ref"] == "00000A01"
    assert chores.spar_foe(_spar(monkeypatch, foes=2).cur) is None
    s.cur["nearby"][0]["hp_base"] = 180.0
    assert chores.spar_foe(s.cur) is None


@pytest.mark.parametrize("strength,used,hp,foe_hp,drawn", [
    (3, 5, 130.0, 40.0, "Club"),  # Strength needs more than Blade can give: blunt, and the weak one
    (8, 5, 130.0, 40.0, "Rusty Iron Dagger"),  # the major gains cover the rest
    (3, 5, 60.0, 40.0, "Steel Longsword"),  # hurt: end it quickly
    (3, 5, 130.0, 200.0, "Steel Longsword"),  # a strong foe gets the best sword
    (10, 9, 130.0, 40.0, "Rusty Iron Dagger"),  # nothing missing: more blows finish the level sooner
    (10, 9, 60.0, 40.0, "Steel Longsword")])  # hurt
def test_the_weapon_fits_the_level_and_the_foe(monkeypatch, strength, used, hp, foe_hp, drawn):
    from vibqa.play import apparel, loot

    def weapon(name, skill, rating):
        return apparel.Weapon(name, skill, False, rating, 1.0, 100, 5, False)

    gear = {"000000B1": weapon("Steel Longsword", "Blade", 12),
            "000000B2": weapon("Rusty Iron Dagger", "Blade", 4),
            "000000B3": weapon("Iron Mace", "Blunt", 11), "000000B4": weapon("Club", "Blunt", 5)}
    names = ("Strength", "Willpower", "Endurance", "Speed", "Agility", "Intelligence", "Personality", "Luck")
    s = SimpleNamespace(
        goal={"success": {"ready": True}}, apparel=apparel.Catalog({}, gear), saved_stats={
            "attributes": dict.fromkeys(names, 50), "skill_advance_count": used, "ready_to_level_up": False,
            "attribute_skill_counts": [{**dict.fromkeys(names, 10), "Strength": strength}]},
        cur={"mode": 1, "hp": hp, "pos": [0.0, 0.0, 0.0], "possessions": {"max_hp": 130.0, "items": [
            dict(id=f, ft=33, count=1, equipped=False) for f in gear]},
            "nearby": [dict(ref="0x00000A01", base="0x1", ft=36, pos=[300.0, 0.0, 0.0], dead=0, hostile=1,
                            hp_base=foe_hp)]})
    monkeypatch.setattr(loot._Search, "wear", lambda self, names, blunt=False: names)
    if foe_hp == 40.0 and hp == 130.0:  # with a broken shield nothing is drawn out (nat_01_zf)
        assert chores.ready_weapon(s, "00000A01") in ("Steel Longsword", "Iron Mace")
    monkeypatch.setattr(chores, "shield_ready", lambda session: True)
    assert chores.ready_weapon(s, "00000A01") == drawn


def test_with_nothing_left_to_gain_a_weak_foe_gets_the_best_weapon(monkeypatch):
    # Veyra took a Steel Mace to each lone weak enemy, with Strength and Blade at 100.
    from vibqa.play import apparel, loot

    gear = {"000000B1": apparel.Weapon("Steel Longsword", "Blade", False, 12, 1.0, 100, 5, False),
            "000000B2": apparel.Weapon("Rusty Iron Dagger", "Blade", False, 4, 1.0, 100, 5, False),
            "000000B3": apparel.Weapon("Steel Mace", "Blunt", False, 11, 1.0, 100, 5, False)}
    names = ("Strength", "Willpower", "Endurance", "Speed", "Agility", "Intelligence", "Personality", "Luck")
    saved = {"attributes": dict.fromkeys(names, 50), "skill_advance_count": 5, "ready_to_level_up": False,
             "skills": {"Blade": 60, "Blunt": 32},
             "attribute_skill_counts": [{**dict.fromkeys(names, 10), "Strength": 3}]}
    s = SimpleNamespace(
        goal={"success": {"ready": True}}, apparel=apparel.Catalog({}, gear), saved_stats=saved,
        broken_items={"000000B2"}, training=SimpleNamespace(points_left=lambda saved, skill: None),
        cur={"mode": 1, "hp": 130.0, "pos": [0.0, 0.0, 0.0], "possessions": {"max_hp": 130.0, "items": [
            dict(id=f, ft=33, count=1, equipped=False) for f in gear]},
            "nearby": [dict(ref="0x00000A01", base="0x1", ft=36, pos=[300.0, 0.0, 0.0], dead=0, hostile=1,
                            hp_base=40.0)]})
    monkeypatch.setattr(loot._Search, "wear", lambda self, names, blunt=False: names)
    monkeypatch.setattr(chores, "shield_ready", lambda session: True)
    assert chores.practice_fight(s, "00000A01") and chores.ready_weapon(s, "00000A01") == "Steel Mace"
    assert chores.blade_to_mend(s) == ("000000B2", "Rusty Iron Dagger")
    saved["skills"]["Blade"] = saved["attributes"]["Strength"] = 100
    assert not chores.practice_fight(s, "00000A01")
    assert chores.ready_weapon(s, "00000A01") == "Steel Longsword"
    assert not chores.spares_the_level(s, "00000A01") and chores.blade_to_mend(s) is None


def test_a_fight_with_the_lesser_weapon_to_spare_the_level_is_watched_too(monkeypatch):
    """Mograsha fought a bandit with a Club and fled. The longsword in the pack hits four times as hard."""
    from vibqa.play import apparel, loot

    gear = {"000000B1": apparel.Weapon("Longsword of Sapping", "Blade", False, 14, 1.0, 100, 5, False),
            "000000B3": apparel.Weapon("Club", "Blunt", False, 7, 0.9, 100, 5, False)}
    foe = dict(ref="0x00000A01", base="0x1", ft=35, pos=[300.0, 0.0, 0.0], dead=0, hostile=1, hp=121.0,
               hp_base=121.0)
    s = SimpleNamespace(
        goal={"success": {"ready": True}}, apparel=apparel.Catalog({}, gear), broken_items=set(),
        saved_stats={"skills": {"Blade": 46, "Blunt": 20}},
        training=SimpleNamespace(points_left=lambda *a: 2.0),
        cur={"mode": 1, "hp": 293.0, "pos": [0.0, 0.0, 0.0], "world_frame": 100, "nearby": [foe],
             "possessions": {"max_hp": 293.0, "items": [
                 dict(id=f, ft=33, count=1, equipped=f == "000000B3") for f in gear]}})
    monkeypatch.setattr(loot._Search, "wear", lambda self, names, blunt=False: names)
    monkeypatch.setattr(chores, "practice_fight", lambda session, ref, strict=False: False)
    monkeypatch.setattr(chores.leveling, "arm_to_train", lambda session: "Blunt")
    monkeypatch.setattr(chores.leveling, "plan", lambda now: {"hold": True})
    assert chores.lesser_arm(s, "00000A01") == "Blunt" and chores.ready_weapon(s, "00000A01") is None
    over = chores.watch_cost(s, "00000A01")
    assert over(s.cur) is None
    assert over({**s.cur, "hp": 200.0, "nearby": [dict(foe, hp=105.0)]}) == "costs too much"
    assert chores.ready_weapon(s, "00000A01", earnest=True) == "Longsword of Sapping"
    s._dear_foes = {"00000001"}  # and the next one of them gets the good one at once
    assert chores.lesser_arm(s, "00000A01") is None and chores.watch_cost(s, "00000A01") is None
    assert chores.ready_weapon(s, "00000A01") == "Longsword of Sapping"


def _dressed(monkeypatch, *, strength=5, endurance=15, hp=130.0, foes=1, heavy_on=True, extra=()):
    from vibqa.play import apparel, loot

    names = ("Strength", "Willpower", "Endurance", "Speed", "Agility", "Intelligence", "Personality", "Luck")
    gear = {"000000A1": apparel.Piece("Rusty Iron Cuirass", 4, 9.0, 30.0, False, True),
            "000000A2": apparel.Piece("Rusty Iron Greaves", 8, 5.5, 18.0, False, True),
            "000000A3": apparel.Piece("Rough Leather Cuirass", 4, 4.0, 6.0, False, False)}
    gear |= dict(extra)
    foe = dict(base="0x1", ft=36, pos=[300.0, 0.0, 0.0], dead=0, hostile=1, hp_base=40.0)
    s = SimpleNamespace(
        goal={"success": {"ready": True}}, apparel=apparel.Catalog(gear, {}), seq=0, saved_stats={
            "attributes": dict.fromkeys(names, 50), "skill_advance_count": 6, "ready_to_level_up": False,
            "attribute_skill_counts": [
                {**dict.fromkeys(names, 10), "Strength": strength, "Endurance": endurance}]},
        cur={"mode": 1, "hp": hp, "pos": [0.0, 0.0, 0.0], "possessions": {"max_hp": 130.0, "items": [
            dict(id=f, ft=20, count=1, equipped=f != "000000A4" and (f != "000000A3") is heavy_on)
            for f in gear]},
            "nearby": [dict(foe, ref=f"0x00000A0{n + 1}") for n in range(foes)]})
    monkeypatch.setattr(loot._Search, "wear", lambda self, names, blunt=False: list(names))
    monkeypatch.setattr(loot._Search, "take_off", lambda self, names: list(names))
    monkeypatch.setattr(chores, "shield_ready", lambda session: True)
    return chores.ready_armor(s, "00000A01")


@pytest.mark.parametrize("left,gains,near", [
    (46.5, [], False), (12.6, [], False), (3.6, [], True), (3.6, ["Heavy Armor"], False), (None, [], True)])
def test_the_steel_stays_on_while_its_next_rank_is_far(monkeypatch, left, gains, near):
    # shara_after_023 changed seven pieces and back for each foe, with ten hits to go
    s = SimpleNamespace(saved_stats={}, _unsaved_gains=gains,
                        training=SimpleNamespace(points_left=lambda saved, skill: left))
    assert chores.armor_rank_near(s) is near
    monkeypatch.setattr(chores, "armor_rank_near", lambda session: near)
    assert bool(_dressed(monkeypatch).get("took_off")) is near


def test_heavy_pieces_come_off_while_only_blunt_gains_are_wanted(monkeypatch):
    assert _dressed(monkeypatch) == {"put_on": ["Rough Leather Cuirass"], "took_off": ["Rusty Iron Greaves"]}


@pytest.mark.parametrize("case", [
    dict(endurance=8), dict(hp=70.0), dict(foes=2), dict(strength=10), dict(strength=9)])
def test_they_stay_on_or_go_back_on_for_every_other_fight(monkeypatch, case):
    # Endurance wants Heavy Armor gains, she is hurt, two foes, nothing is missing, or majors to spare.
    assert _dressed(monkeypatch, **case) == {}
    assert set(_dressed(monkeypatch, heavy_on=False, **case)["put_on"]) == {
        "Rusty Iron Cuirass", "Rusty Iron Greaves"}


@pytest.mark.parametrize("runs,fights,outcome,steps,ran", [
    (["hp_low"], [], "hp_low", 5, 5),  # counted once
    (["reached", "hp_low"], ["timeout"], "hp_low", 17, 10),  # the later word, and the first fight's steps
    (["reached", "reached"], ["timeout", "killed"], "killed", 24, 10),
])
def test_a_chase_adds_up_every_run_and_fight(monkeypatch, runs, fights, outcome, steps, ran):
    left, blows = iter(runs), iter(fights)
    monkeypatch.setattr(chores, "charge", lambda s, ref: dict(outcome=next(left), steps=5, frames=50))
    out = chores.run_down(SimpleNamespace(), "FF000001", lambda: dict(
        outcome=next(blows), steps=7, frames=70))
    assert (out["outcome"], out["steps"], out["frames"], out["ran"]) == (outcome, steps, steps * 10, ran)


def _shooters(*foes):
    return {"mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": [
        dict(ref=f"0xFF00000{n}", ft=35, pos=[0.0, 500.0 + 100 * n, 0.0], hostile=1, dead=0, strat=strat,
             hp_base=hp) for n, (strat, hp) in enumerate(foes, 1)]}


@pytest.mark.parametrize("foes,run", [
    ([(2, 32.0)], True), ([(4, 47.0)], True),  # one bowman or caster
    ([(2, 32.0), (2, 32.0)], True), ([(2, 32.0)] * 3, True),  # weak bowmen only
    ([(4, 47.0), (4, 47.0)], False),  # two casters hurt
    ([(2, 32.0), (1, 40.0)], False), ([(2, 32.0), (2, 176.0)], False), ([(2, 32.0)] * 4, False),
    ([(1, 32.0)], False)])
def test_weak_bowmen_are_run_down_even_a_few_at_a_time(foes, run):
    assert chores.weak_shooter(_shooters(*foes), "FF000001") is run


def _charge_at_door(*, warning=False, hud=(), state=3):
    door = dict(ref="0x0008D76D", ft=24, pos=[0, 50, 0], open_state=state)
    foe = dict(ref="0xFF000A85", ft=35, pos=[0, 700, 0], hostile=1, dead=0)
    obs = dict(mode=1, pos=[0, 0, 0], hp=130, nearby=[door, foe], crime_warning=warning, hud=hud,
               target=dict(ref=door["ref"], form_type=24), frames_run=10)
    s = SimpleNamespace(cur=obs, seq=0, names_index=SimpleNamespace(load_doors=set()))

    def step(turn, kind):
        assert kind == "charge" and f"key_down 0x{protocol.KEY_DIK['activate']:02X}" not in turn.text()
        s.seq += 1
        return obs

    s.step = step
    return s


@pytest.mark.parametrize("warning,hud,load,outcome", [
    (False, [], False, "closed_door"), (False, ["Needs a Key"], False, "locked_door"),
    (True, [], False, "closed_door"), (None, [], False, "closed_door"), (False, [], True, "closed_door"),
])
def test_charge_returns_a_blocking_door_without_activating_or_fighting(warning, hud, load, outcome):
    # nat_01_r t87: three stalled steps against one closed door suffice to hand control back.
    s = _charge_at_door(warning=warning, hud=hud)
    if load:
        s.names_index.load_doors.add("0008D76D")
    out = chores.run_down(s, "FF000A85", lambda: pytest.fail("fought through a door"))
    assert (out["outcome"], out["blocked_by"]) == (outcome, "0008D76D")
    assert ("activate" in out["hint"].lower()) == (warning is False and not hud and not load)
    assert (out["ran"], out["steps"], out["frames"]) == (3, 3, 30)
    assert not ui_memory(s).run_down


@pytest.mark.parametrize("case", ["open", "opening", "unknown", "changed", "moving", "lost_target"])
def test_charge_continues_until_melee_without_a_persistent_closed_door(case):
    s = _charge_at_door(state={"open": 1, "opening": 2, "unknown": None}.get(case, 3))
    walk = s.step

    def step(turn, kind):
        obs = walk(turn, kind)
        if case == "moving":
            obs["pos"][1] += 35
        if s.seq == 2:
            if case == "changed":
                obs["target"]["ref"] = obs["nearby"][0]["ref"] = "0x0008D76E"
            if case == "lost_target":
                obs.pop("target")
        if s.seq == 4:
            obs["nearby"][1]["pos"][1] = 200
        return obs

    s.step = step
    out = chores.run_down(s, "FF000A85", lambda: dict(outcome="killed", steps=2, frames=17))
    assert (out["outcome"], out["ran"], out["steps"], out["frames"]) == ("killed", 4, 6, 57)


def test_a_spare_heavy_piece_does_not_hide_the_light_one(monkeypatch):
    # Codex, leveling_review.md: the torso was left bare with a leather cuirass in the pack.
    from vibqa.play import apparel

    spare = {"000000A4": apparel.Piece("Iron Cuirass", 4, 10.0, 30.0, False, True)}
    assert _dressed(monkeypatch, extra=spare) == {
        "put_on": ["Rough Leather Cuirass"], "took_off": ["Rusty Iron Greaves"]}


def test_gear_taken_off_for_training_goes_back_on_and_is_not_reported_as_broken(monkeypatch):
    from vibqa.play import care, session

    iron = {"id": "000000A1", "ft": 20, "count": 1, "equipped": True}
    shield = {"id": "000000A5", "ft": 20, "count": 1, "equipped": True}
    told = []
    s = SimpleNamespace(cur={"possessions": {"items": [iron, shield]}, "nearby": []}, new_game=True, goal={},
                        _known_too_strong=lambda ref: None)
    monkeypatch.setattr(chores, "ready_weapon", lambda s, ref: None)
    monkeypatch.setattr(chores, "ready_armor", lambda s, ref: iron.update(equipped=False) or {"off": 1})
    monkeypatch.setattr(care, "attack", lambda s, ref, style: shield.update(equipped=False) or {"did": 1})
    monkeypatch.setattr(session.PlaySession, "_note_broken_gear",
                        lambda self, worn, result, after=None: told.append((worn, after)))
    monkeypatch.setattr(chores, "worn_names", lambda s: [n for n, i in (("Iron", iron), ("Shield", shield))
                                                         if i["equipped"]])
    monkeypatch.setattr(chores, "outfit", chores.worn_names)
    monkeypatch.setattr(chores, "practice_fight", lambda s, ref: True)
    wanted = []
    monkeypatch.setattr(chores, "redress", lambda s, before, during: wanted.append(
        [n for n in before if n not in during]) or ["Iron"])
    s._watch_fight = lambda ref, run: session.PlaySession._watch_fight(s, ref, run)
    out = session.PlaySession._skill_for(s, {"type": "attack", "ref": "00000A01"})()
    assert told == [({"000000A5"}, s.cur)]  # only what was worn when the fight began, seen before redressing
    assert wanted == [["Iron"]] and out["back_on"] == ["Iron"]  # the shield broke: it is not put back on
    assert s._practice_fight is False


@pytest.mark.parametrize("hp_base,used,hostile,refused", [
    (150.0, 8, 0, True), (150.0, 8, 1, False), (40.0, 8, 1, False), (150.0, 7, 0, False)])
def test_two_majors_from_the_end_no_far_foe_is_sought_out(hp_base, used, hostile, refused):
    # Codex: against a strong one the heavy armor stays on, and one fight can use both of the last gains. One
    # that is after her already is no choice (shara_after_024 m8).
    from vibqa.play import preparation

    names = ("Strength", "Willpower", "Endurance", "Speed", "Agility", "Intelligence", "Personality", "Luck")
    s = SimpleNamespace(goal={"success": {"ready": True}}, saved_stats={
        "attributes": dict.fromkeys(names, 50), "skill_advance_count": used, "ready_to_level_up": False,
        "attribute_skill_counts": [{**dict.fromkeys(names, 10), "Strength": 8}]}, cur={
            "mode": 1, "hp": 130.0, "pos": [0.0, 0.0, 0.0], "possessions": {"max_hp": 130.0, "items": []},
            "nearby": [dict(ref="0x00000A01", base="0x1", ft=36, pos=[852.0, 0.0, 0.0], dead=0,
                            hostile=hostile, hp_base=hp_base)]})
    out = preparation._ends_the_level(s, {"type": "attack", "ref": "00000A01"})
    assert bool(out) is refused
    s.opt = SimpleNamespace(goal="own_life")  # there it may be what a quest is about (AI-431)
    assert preparation._ends_the_level(s, {"type": "attack", "ref": "00000A01"}) is None


@pytest.mark.parametrize("dist,tries,off", [(900.0, 2, True), (300.0, 1, False)])
def test_a_refused_change_of_clothes_is_tried_again_while_there_is_time(monkeypatch, dist, tries, off):
    # nat_01_w t983: "You cannot change weapons while attacking", and she fought in full steel.
    from vibqa.play import loot

    asked = []
    monkeypatch.setattr(chores, "foe_distance", lambda obs, ref: dist)
    monkeypatch.setattr(loot._Search, "step", lambda self, action, kind, frames=6: None)
    real = monkeypatch.setattr

    def patch(where, name, value, *rest):
        if name == "take_off":
            def value(self, names):
                asked.append(names)
                return list(names) if len(asked) > 1 else []
        real(where, name, value, *rest)

    monkeypatch.setattr = patch
    out = _dressed(monkeypatch)
    assert len(asked) == tries and ("took_off" in out) is off and ("still_on" in out) is not off


def test_what_the_game_refuses_to_put_back_on_is_tried_again(monkeypatch):
    # nat_01_x t1090: the armor went back on, but the sword did not, right after the last swing.
    from vibqa.play import loot

    waits, asked = [], []

    def step(self, action, kind, frames=6):
        waits.append(frames)
        self.s.cur["body"]["act"] = 3 if len(waits) < 4 else -1  # the swing follows through for a while

    monkeypatch.setattr(loot._Search, "step", step)

    def wear(self, names, blunt=False):
        asked.append(list(names))
        return [n for n in names if n != "Sword" or len(asked) > 1]

    monkeypatch.setattr(loot._Search, "wear", wear)
    s = SimpleNamespace(cur={"mode": 1, "nearby": [], "pos": [0.0, 0.0, 0.0], "body": {"act": 2}}, seq=0)
    assert chores.redress(s, ["Sword", "Boots", "Shield"], ["Mace", "Shield"]) == ["Boots", "Sword"]
    assert asked == [["Sword", "Boots"], ["Sword"]] and len(waits) == 4


def _foe(ref, x, **extra):
    return dict(ref=ref, base="0x1", ft=36, pos=[x, 0.0, 0.0], dead=0, hostile=1, hp_base=40.0, **extra)


def test_a_foe_that_came_through_the_door_first_is_not_alone():
    # nat_01_x m15: three bandits followed through a door. One was there first, and the armor came off for it.
    from vibqa.play import preparation

    s = SimpleNamespace(goal={"success": {"ready": True}}, cur={
        "mode": 1, "hp": 130.0, "pos": [0.0, 0.0, 0.0], "possessions": {"max_hp": 130.0}, "world_frame": 1000,
        "nearby": [_foe("0x00000A01", 500.0), _foe("0x00000A02", 600.0)]})
    preparation.note_foes(s, s.cur)
    s.cur = {**s.cur, "world_frame": 1100, "nearby": [_foe("0x00000A01", 500.0)]}
    assert not chores.practice_fight(s, "00000A01", strict=True)
    s.cur["world_frame"] = 1000 + preparation.FOLLOW_FRAMES
    assert chores.practice_fight(s, "00000A01", strict=True)


@pytest.mark.parametrize("other,alone", [
    (dict(x=900.0, ft=35, weapon_drawn=1), False), (dict(x=2200.0, weapon_drawn=1), False),
    (dict(x=900.0, ft=35), True), (dict(x=4500.0, weapon_drawn=1), True),
    (dict(x=900.0, weapon_drawn=1, dead=1), True)])
def test_no_practice_in_the_middle_of_a_battle(other, alone):
    # shara_after_023 m19, m23 and m25: Savlian's men fought the Daedra, and only one of those was after her
    other = dict(other)
    s = SimpleNamespace(goal={"success": {"ready": True}}, cur={
        "mode": 1, "hp": 130.0, "pos": [0.0, 0.0, 0.0], "possessions": {"max_hp": 130.0}, "world_frame": 1000,
        "nearby": [_foe("0x00000A01", 500.0, weapon_drawn=1),
                   {**_foe("0x00000A02", other.pop("x")), "hostile": 0, **other}]})
    assert chores.practice_fight(s, "00000A01") is alone


@pytest.mark.parametrize("hp_base,blade,expected", [
    (20, 37, True), (20, 45, True), (4, 37, False), (20, 46, False)])
def test_a_weak_foe_trains_blade_and_block_together(monkeypatch, hp_base, blade, expected):
    monkeypatch.setattr(chores, "spar_foe", lambda obs: {"ref": "F1", "hp_base": hp_base})
    monkeypatch.setattr(chores, "practice_fight", lambda session, ref: True)
    monkeypatch.setattr(chores.leveling, "current", lambda session: {
        "skills": {"Blade": blade}, "level": 4, "caster": True})
    assert chores.duel_instead(SimpleNamespace(cur={}), "F1") is expected


@pytest.mark.parametrize("hp,others,why", [
    (130.0, [], None), (130.0, [900.0], "another enemy came"), (130.0, [3000.0], None), (60.0, [], None),
    (50.0, [], "hurt")])
def test_practice_turns_into_a_real_fight(hp, others, why):
    obs = {"mode": 1, "hp": hp, "pos": [0.0, 0.0, 0.0], "possessions": {"max_hp": 130.0}, "nearby": [
        _foe("0x00000A01", 100.0), *(_foe(f"0x00000B0{n}", x) for n, x in enumerate(others))]}
    assert chores.practice_over(obs, "00000A01") == why


def test_after_a_fight_the_best_sword_is_in_hand():
    from vibqa.play import apparel

    def arm(name, skill, damage):
        return apparel.Weapon(name, skill, False, damage, 1.0, 100, 5, False)

    gear = apparel.Catalog({"000000A1": apparel.Piece("Steel Boots", 32, 4.5, 10.0, False, True)}, {
        "000000B1": arm("Longsword", "Blade", 13), "000000B2": arm("Dagger", "Blade", 3),
        "000000B3": arm("Iron Mace", "Blunt", 10)})

    def wearing(*on):
        return SimpleNamespace(apparel=gear, cur={"mode": 1, "possessions": {"items": [
            dict(id=f, count=1, equipped=f in on)
            for f in ("000000A1", "000000B1", "000000B2", "000000B3")]}})

    before = chores.outfit(wearing("000000A1", "000000B3"))
    assert before == ["Steel Boots", "Longsword"]
    real = wearing("000000A1", "000000B1")
    assert chores.redress(real, before, chores.worn_names(real)) == []  # nothing to change, and no wait
    assert [n for n in before if n not in chores.worn_names(wearing("000000B2"))] == before


@pytest.mark.parametrize("mended", [True, False])
def test_the_field_repair_leaves_gear_from_90_percent_alone(monkeypatch, mended):
    # The user, on shara_kv_01: "doesn't need to over do repairs". A sword at 97 took a hammer each time.
    asked = []

    def maintain(session, threshold, limit, whole_round, keep=0):
        asked.append((threshold["ARMO"], keep))
        return {"outcome": "complete" if mended else "no_eligible_gear", "steps": 3, "frames": 30,
                "repairs": [{"label": "Boots"}] if mended else []}

    monkeypatch.setattr(chores.field_repair, "maintain", maintain)
    monkeypatch.setattr(skills, "_hostiles", lambda obs, d: set())
    s = SimpleNamespace(cur={"mode": 1, "possessions": {"items": [{"id": "0000000C", "count": 9}]}},
                        name_of=lambda ref, base: None)
    out = chores.repair(s)
    assert asked == [(90, 0)] and out["steps"] == 3
    assert ("90 percent or better" in out.get("hint", "")) is not mended


@pytest.mark.parametrize("hammers, line, comes, outcome", [
    (9, "You cannot repair items when enemies are nearby.", 4, "enemies_near"),
    (9, "Autosaving...", 1, "hammer_unavailable"),
    (0, "You cannot repair items when enemies are nearby.", 4, "hammer_unavailable")])
def test_a_repair_that_enemies_forbid_is_not_laid_to_the_hammers(monkeypatch, hammers, line, comes, outcome):
    """In vanilla_new_knight_031 "Quicksaving..." was still on the screen, and the line behind it was never
    read. The plan went on without repairs, among the enemies that nobody had told of."""
    monkeypatch.setattr(chores.field_repair, "maintain", lambda session, *a, **k: {
        "outcome": "hammer_unavailable", "steps": 4, "frames": 136, "repairs": []})
    monkeypatch.setattr(skills, "_hostiles", lambda obs, d: set())
    looks = []

    def step(turn, kind):
        looks.append(kind)
        s.cur = {**s.cur, "hud_since": [line] if len(looks) == comes else [], "frames_run": 30}
        return s.cur

    s = SimpleNamespace(cur={"mode": 1, "hud": ["Quicksaving..."], "possessions": {
        "items": [{"id": "0000000C", "count": hammers}] if hammers else []}},
        name_of=lambda ref, base: None, seq=0, step=step)
    out = chores.repair(s)
    assert out["outcome"] == outcome and out["steps"] == 4 + len(looks)
    assert len(looks) == (0 if not hammers else comes if outcome == "enemies_near" else chores.NEWS)


@pytest.mark.parametrize("ends,outcome,moves", [
    (["killed"], "killed", []), (["blocked_view", "killed"], "killed", ["left", "forward"]),
    (["blocked_view"] * 5, "stuck", ["left", "forward", "right", "forward", "right", "forward", "left",
                                     "forward"])])
def test_a_post_between_two_fighters_is_stepped_around(monkeypatch, ends, outcome, moves):
    # nat_01_zg: 2,500 steps of swinging at a mine post, 75 units from a bowman.
    went, left = [], iter(ends)
    monkeypatch.setattr(protocol, "compile_action", lambda action, seq, real=protocol.compile_action: (
        real(action, seq) and action))
    s = SimpleNamespace(cur={"mode": 1, "nearby": [{"ref": "0x00000A01", "los": 0}]}, seq=0,
                        step=lambda turn, kind: went.append(turn["dir"]) or {"frames_run": 50})
    out = chores.around(s, lambda: {"outcome": next(left), "steps": 10, "frames": 100, "swings": 2},
                        "00000A01")
    assert out["outcome"] == outcome and went == moves
    assert out["swings"] == 2 * len(ends) and out["steps"] == 10 * len(ends) + len(moves)


@pytest.mark.parametrize("los,outcome", [(0, "blocked_view"), (1, "timeout"), (None, "timeout")])
def test_spar_does_not_hold_the_shield_up_to_a_post(monkeypatch, los, outcome):
    s = _spar(monkeypatch, blow=0.0, rises_at=10**9)
    s.cur["nearby"][0]["los"] = los
    assert chores.spar(s, "00000A01")["outcome"] == outcome


def test_spar_ends_when_the_shield_breaks(monkeypatch):
    # nat_01_zg t5113: the Fur Shield came off, and the sword went on blocking.
    s, whole = _spar(monkeypatch, rises_at=10**9), iter([True] * 4)
    monkeypatch.setattr(chores, "shield_ready", lambda session: next(whole, False))
    out = chores.spar(s, "00000A01")
    assert out["outcome"] == "no_shield" and out["steps"] <= 6


@pytest.mark.parametrize("notices,outcome", [(True, "gained"), (False, "stuck")])
def test_spar_walks_up_to_a_foe_that_has_not_seen_her(monkeypatch, notices, outcome):
    s = _spar(monkeypatch)
    s.cur["nearby"][0].update(pos=[0.0, 1600.0, 0.0], hostile=0)

    def go_to(session, ref):
        if notices:
            session.cur["nearby"][0].update(pos=[0.0, 120.0, 0.0], hostile=1)
        return {"outcome": "hostile_near" if notices else "stuck", "steps": 5, "frames": 300}

    monkeypatch.setattr(chores.skills, "go_to", go_to)
    assert chores.spar(s, "00000A01")["outcome"] == outcome


def test_a_broken_practice_dagger_is_mended_and_the_sword_stays_in_hand(monkeypatch):
    # nat_01_zzr broke it on an imp. Repair took worn gear only, so Blade came at three blows a foe.
    from vibqa.play import apparel, field_repair

    arms = {"000000B1": apparel.Weapon("Longsword", "Blade", False, 13, 1.0, 100, 5, False),
            "000000B2": apparel.Weapon("Dagger", "Blade", False, 3, 1.0, 100, 5, False),
            "000000B9": apparel.Weapon("Club", "Blunt", False, 8, 1.0, 100, 5, False)}
    items = [dict(id="000000B1", ft=33, count=1, equipped=True), dict(id="000000B2", ft=33, count=1)]
    s = SimpleNamespace(
        goal={"success": {"ready": True}}, apparel=apparel.Catalog({}, arms), broken_items={"000000B2"},
        training=SimpleNamespace(durability={f: ("WEAP", a.name, 100, False) for f, a in arms.items()}),
        cur={"mode": 1, "possessions": {"items": items, "items_complete": True}},
        name_of=lambda ref, fid: arms[fid].name)
    assert chores.blade_to_mend(s) == ("000000B2", "Dagger")
    assert set(field_repair._worn_gear(s, True)) == {"Longsword", "Dagger"}
    assert set(field_repair._worn_gear(s)) == {"Longsword"}
    worn = []
    monkeypatch.setattr(chores.loot._Search, "wear", lambda self, names, **kw: worn.extend(names) or names)
    monkeypatch.setattr(chores, "_mend_round", lambda *a: {
        "outcome": "complete", "steps": 1, "frames": 1, "repairs": [{"label": "Dagger"}]})
    assert "hint" not in chores.repair(s)
    assert not worn
    # shara_after_069's katana is enchanted, and the hammers did not list it.
    monkeypatch.setattr(chores, "_mend_round", lambda *a: {"outcome": "no_eligible_gear", "repairs": []})
    s.broken_items = {"000000B1", "000000B9"}  # the second was sold long ago
    assert chores.repair(s)["hint"].startswith("Longsword stays broken")
    s.broken_items = set()
    assert chores.blade_to_mend(s) is None and set(field_repair._worn_gear(s, True)) == {"Longsword"}
    items.pop()  # the sword alone is no practice weapon
    assert chores.practice_blade(s) is None


@pytest.mark.parametrize("hp,foe_hp,why", [
    (175.0, 57.4, None),  # too early to judge
    (163.0, 52.4, "costs too much"),  # the Timber Wolf of nat_01_zzzc: 37 health for 8 of its 60
    (160.0, 20.0, None),  # an imp: dear, but nearly done
    (79.0, 1.0, "hurt")])
def test_a_practice_fight_that_costs_too_much_turns_into_a_real_one(hp, foe_hp, why):
    foe = dict(_foe("0x00000A01", 100.0), hp=60.0)
    obs = {"mode": 1, "hp": 200.0, "pos": [0.0, 0.0, 0.0], "possessions": {"max_hp": 200.0}, "nearby": [foe]}
    start = chores.practice_start(obs, "00000A01")
    assert start == (200.0, 60.0)
    obs.update(hp=hp, nearby=[dict(foe, hp=foe_hp)])
    assert chores.practice_over(obs, "00000A01", start) == why


def test_a_practice_fight_is_short():
    """rt_life_23: a rusty mace, 1.2 a blow, a Dremora with 120 health. Four minutes, near the Sigil Stone."""
    obs = {"mode": 1, "hp": 200.0, "pos": [0.0, 0.0, 0.0], "possessions": {"max_hp": 200.0},
           "world_frame": 9000, "nearby": [dict(_foe("0x00000A01", 100.0), hp=60.0)]}
    start = chores.practice_start(obs, "00000A01")
    assert chores.practice_over(obs, "00000A01", start, 9000 - 60 * 30) is None
    assert chores.practice_over(obs, "00000A01", start, 9000 - 60 * 50) == "long enough"


@pytest.mark.parametrize("friends", [{}, {0x31BC6: 1000}])
def test_no_practice_while_somebody_goes_with_her(monkeypatch, friends):
    monkeypatch.setattr(chores, "shield_ready", lambda session: True)
    s = SimpleNamespace(goal={"success": {"ready": True}}, _companions=friends, cur={
        "mode": 1, "hp": 130.0, "pos": [0.0, 0.0, 0.0], "possessions": {"max_hp": 130.0},
        "nearby": [_foe("0x00000A01", 500.0)]})
    assert chores.practice_fight(s, "00000A01") is not bool(friends)


def test_a_foe_that_cost_too_much_is_not_practiced_on_again(monkeypatch):
    monkeypatch.setattr(chores, "shield_ready", lambda session: True)
    foe = dict(_foe("0x00000A01", 500.0), hp_base=60.0)
    s = SimpleNamespace(goal={"success": {"ready": True}}, cur={
        "mode": 1, "hp": 130.0, "pos": [0.0, 0.0, 0.0], "possessions": {"max_hp": 130.0}, "nearby": [foe]})
    assert chores.practice_fight(s, "00000A01")
    s._dear_foes = {chores.spar_foe(s.cur)["base"]}
    assert not chores.practice_fight(s, "00000A01")


DOOR = "00000D01"


def _barred(door=None, foe=None, **obs):
    door = {"ref": f"0x{DOOR}", "ft": 24, "open_state": 3, "pos": [0.0, 300.0, 200.0],
            "mid": [0.0, 100.0, 60.0], "rad": 190.0, **(door or {})}
    foe = {"ref": "0x00000A01", "ft": 36, "hostile": 1, "los": 0, "pos": [20.0, 220.0, 0.0], **(foe or {})}
    cur = {"mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": [door, foe], "crime_warning": False,
           "target": {"ref": f"0x{DOOR}", "form_type": 24}, **obs}
    return SimpleNamespace(cur=cur, seq=0, names_index=SimpleNamespace(load_doors={"00000D02"}))


@pytest.mark.parametrize("door,goal,barred", [
    ({}, [20, 220, 0], True), ({}, [-90, 400, 0], True),
    ({"open_state": 1}, [20, 220, 0], False), ({"open_state": 2}, [20, 220, 0], False),
    ({"ref": "0x00000D02"}, [20, 220, 0], False),  # leads to another place
    ({}, [20, 60, 0], False),  # it is on our side
    ({}, [0, -220, 0], False), ({}, [400, 0, 0], False),  # the door is behind us, or beside the line
    ({"mid": [0.0, 100.0, 500.0]}, [20, 220, 0], False),  # a floor above
    ({"mid": None}, [20, 220, 0], False)])
def test_a_shut_door_across_the_way_is_known_from_where_it_is_drawn(door, goal, barred):
    s = _barred(door)
    assert skills.shut_door_between(s, s.cur, goal) == (DOOR if barred else None)


@pytest.mark.parametrize("change, goal, barred", [
    ({}, [-4216, -2423, 128], True),
    ({"target": None}, [-4216, -2423, 128], False),
    ({}, [-4447, -2650, 128], False),  # she looks at the door, and the goal is at her side
    ({}, [-4431, -2424, 128], False)])  # on this side of it
def test_a_tall_door_she_stands_at_is_between_by_the_crosshair(change, goal, barred):
    # A door of Milchar, where batch1_knight_180 stood in five attacks on the Elytra Matron behind it.
    door = {"pos": [-4416.0, -2432.0, 128.0], "mid": [-4472.8, -2423.0, 410.3], "rad": 403.0}
    s = _barred(door, pos=[-4447.0, -2423.3, 129.6], rot=[0.0, 1.5708, 0.0], **change)
    assert skills.shut_door_between(s, s.cur, goal, 200.0) == (DOOR if barred else None)


@pytest.mark.parametrize("change,outcome,pressed", [
    ({}, "killed", 1), ({"crime_warning": True}, "closed_door", 0),
    ({"target": {"ref": f"0x{DOOR}", "form_type": 24, "locked": 1}}, "closed_door", 0)])
def test_a_fight_goes_on_through_a_door_she_may_open(monkeypatch, change, outcome, pressed):
    s, kinds = _barred(**change), []
    monkeypatch.setattr(skills, "locked_target", lambda obs: DOOR if obs["target"].get("locked") else None)

    def step(turn, kind):
        kinds.append(kind)
        s.cur["nearby"][0]["open_state"] = 1
        return {"frames_run": 40}

    def strike():
        shut = s.cur["nearby"][0]["open_state"] == 3
        return {"outcome": "door_shut" if shut else "killed", "blocked_by": DOOR, "steps": 5, "frames": 50,
                "swings": 0}

    s.step = step
    out = chores.around(s, strike, "00000A01")
    assert out["outcome"] == outcome and kinds == ["duel_open_door"] * pressed
    assert out["steps"] == 5 + 6 * pressed


def test_a_door_that_stays_shut_is_tried_once():
    s = _barred()
    s.step = lambda turn, kind: {"frames_run": 40}
    barred = {"outcome": "door_shut", "blocked_by": DOOR, "steps": 1, "frames": 1, "swings": 0}
    out = chores.around(s, lambda: dict(barred))
    assert out["outcome"] == "closed_door" and out["steps"] == 3


@pytest.mark.parametrize("change,goal,between", [
    ({}, [418.1, 433.6, -136.0], True), ({}, [414.6, 356.8, -135.0], True),
    ({}, [505.8, 233.9, -136.0], True),  # past the hinge: that is wall
    ({}, [700.0, 332.0, -137.0], False),  # away from the leaf
    ({"open_state": 3}, [418.1, 433.6, -136.0], False), ({"open_state": 2}, [418.1, 433.6, -136.0], False),
    ({"mid": [543.6, 351.7, 300.0]}, [418.1, 433.6, -136.0], False),  # a floor above
    ({"pos": [549.7, 60.0, -58.7]}, [418.1, 433.6, -136.0], False),  # its point is not at the hinge
    ({"ref": "0x00000D02"}, [418.1, 433.6, -136.0], False)])
def test_the_leaf_of_an_open_door_in_the_way(change, goal, between):
    # The door of Raynil Dralas's room, and shara_after_049 between its leaf and the wall.
    door = {"open_state": 1, "pos": [549.7, 301.9, -58.7], "mid": [543.6, 351.7, -58.7], "rad": 90.5}
    door.update(change)
    s = _barred(door, pos=[575.0, 332.0, -137.0])
    assert skills.open_leaf_between(s, s.cur, goal) == (DOOR if between else None)


def test_without_a_mortar_every_word_on_brewing_says_so(monkeypatch):
    # AI-479: onward_try_045 had eleven Aloe Vera and eleven Lady's Mantle, no mortar, and gathered on.
    s, _ = _world(monkeypatch)
    source = s.cur["possessions"]
    assert preparation.no_mortar(s) == ""
    source["items"] = [i for i in source["items"] if not belongings._mortar_held({"items": [i]}, s.magic)]
    source["items_complete"] = True
    out = chores.brew(s)
    assert out["outcome"] == "no_mortar" and "names the nearest merchant" in out["hint"]
    assert "storage" not in out["hint"]
    s._stash = {"containers": {"0003FC35": {"state": "trusted", "place": "Undertow Cavern",
                                            "items": {"x": {"name": "Novice Mortar & Pestle", "count": 1}}}}}
    assert "in your storage at Undertow Cavern" in preparation.no_mortar(s)
    s._packing = True  # it stays there while she is at Kvatch
    assert preparation.no_mortar(s) == ""
