"""Whole chores as one action: brew a batch, repair what is worn (AI-364).

A potion takes five menu steps, so twenty by hand cost about a hundred model decisions, every one of them the
same. The player decides that it is time to brew and what for; this does the clicking.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from typing import Any

from vibqa.play import (
    advancement,
    belongings,
    bodies,
    care,
    combat_magic,
    edges,
    field_repair,
    foes,
    kit,
    leveling,
    levers,
    loot,
    protocol,
    readiness,
    shed,
    skills,
    staffs,
)
from vibqa.play import protocol as P
from vibqa.play.combat import combat_memory
from vibqa.play.nav import near
from vibqa.play.ui import holdings, menus
from vibqa.play.ui.memory import ui_memory

NO_REPAIR = "enemies are nearby"  # "You cannot repair items when enemies are nearby."
NEWS = 10  # looks, half a second apart, until the lines before it are gone
NO_BREWING = "when enemies are nearby"  # "You cannot create potions when enemies are nearby."
MOST_POTIONS = 40  # per action, so the player regains control
STUCK = 3  # potions in a row that used nothing up
HAMMER, KEEP_HAMMERS = 0xC, shed.KEEP_HAMMERS  # base ID, spares for the field
# Percent. The user: mend gear in the field only below 90. At Kvatch she stopped after each fight to polish a
# sword from 97 (shara_kv_01).
WORN_DOWN = field_repair.WORN_DOWN
CAST_FRAMES = 115  # a heal's animation, 111 to 120 (cast_test_002); its magicka goes about 40 frames in
CAST_SHOWN = 70  # her hand and the light of the spell are in view from about 55 to 95 (cast_test_002)
WAITS = 3  # tries for one wait that the game cuts short
CAST_SLOWER, CAST_MOST = 5, 150  # a press during the animation is lost: then wait longer between casts
PRACTICE_HOURS = 12  # per action
SLOW = 90  # casts for one point, over a minute of real time. Early points take 15 to 30 (AI-579)
SPAR_FRAMES = 3600  # a minute behind the shield per action
SPAR_TICK = 15
SPAR_FLOOR = 0.5  # share of full health at which the foe is finished instead
SPAR_BLOW = 0.12  # a single blow through the shield costing more than this share: too strong to train on
SPAR_FOE_HP = 80.0
BLOCKED_TICKS = 30
CHARGE_FRAMES = 900  # 15 s of running at a shooter
CHARGE_FLOOR = 0.35  # share of full health below which the run is given up
CHARGES = 4  # it runs too: run it down again this often
STRIKE = 220.0
IDLE, SETTLE_TICKS = -1, 12  # the player's own action. Any other bars taking gear off (InventoryMenu.cpp 640)
RETRY_CLEAR = 350.0  # a foe nearer than this leaves no time to try the change of clothes again
LIGHT_HEALTH = 0.6  # share of full health needed to fight a weak foe without the heavy pieces
MEND_FRAMES = 18000  # five minutes of healing by magic
PRACTICE_FOE_HP = 90.0  # a ringleader of 44 took 22 blows of a club and gave back 60 health of 130
WEAK = 0.5  # share of her own full health: a foe with less is weak too (practice_over ends what is dear)
TRAIN_HEALTH = 0.4  # below this share of full health a practice fight turns into a real one
COMPANY = 1200.0  # so does another enemy this near
JOINS = 2000.0  # one this near comes to the fight before there is much practice in it


def recipes(session: Any, query: str | None = None) -> list[tuple[int, dict[str, Any]]]:
    """(potions it makes, pair) for each full batch carried, healing first. `query` keeps one effect, or the
    pair it names: "Bread Loaf + Apple" (nat_01_z).

    A pair that would not go into the mortar is left out for as long as she has the same number of both.
    batch1_knight_021 was sent back to Apple + Corn time after time (AI-797)."""
    from vibqa.play import preparation

    failed = ui_memory(session).unmixed
    found = [m for m in preparation._batches(session, session.cur.get("possessions") or {})
             if failed.get(tuple(m[1]["ingredients"])) != _held(session, m[1]["ingredients"])]
    want = (query or "").strip().casefold()
    parts = [p.strip() for p in re.split(r"[+,&]| and ", want) if p.strip()]
    return [m for m in found if not want or any(want in e.casefold() for e in m[1]["effects"])
            or len(parts) == 2 and any(
                all(p in n.casefold() for p, n in zip(parts, order, strict=True))
                for order in (m[1]["ingredients"], m[1]["ingredients"][::-1]))]


class _Brew(loot._Search):
    """The mortar's menus. Every step reads the menu again and gives up on anything unexpected."""

    used: set[str] = set()

    def menu(self) -> dict[str, Any]:
        for _ in range(loot.OPEN_WAITS):
            menu = loot._menu(self.s)
            if [o.get("label") for o in menu.get("options") or ()] == ["Continue"]:
                self.pick(menu["options"][0]["i"])  # the one-time alchemy tutorial (nat_01_h)
                continue
            if self.past(menu):
                continue
            if menu:
                return menu
            self.step(None, "brew_wait")
        return {}

    def row(self, kind: str, *labels: str) -> dict[str, Any] | None:
        menu = self.menu()
        if menu.get("kind") != kind:
            return None
        return next((o for label in labels for o in menu["options"] if o.get("label") == label), None)

    def scroll_to(self, kind: str, *labels: str) -> dict[str, Any] | None:
        found = menus.rows(self, kind, set(labels))
        return min(found, key=lambda o: labels.index(o["label"]), default=None)

    def open(self) -> bool:
        self.step({"type": "press", "key": "inventory"}, "brew_open")
        found = menus.rows(self, "inventory", lambda name: "mortar" in name.casefold(), tab="Alchemy tab")
        return bool(found) and self.pick(found[0]["i"]) in menus.MOVED and (
            self.menu().get("kind") == "alchemy")

    def mix(self, names: list[str]) -> bool:
        """Put each ingredient in a slot, unless the last potion left it there.

        In any order: a proxy from before AI-797 shows 160 tiles of a menu, and a long list needs more.
        nat_01_z had Apple on the screen and not in the view. With one in, the game lists only what goes with
        it (Codex)."""
        old, self.used = self.used - set(names), set(names)
        for name in old:  # the last recipe's other half is still in its slot, and its list offers Remove
            if (slot := self.row("alchemy", name)) is None:
                continue
            self.pick(slot["i"])
            out = self.row("item_selection", "Remove")
            if out is None:
                return False
            self.pick(out["i"])
        for _ in names:
            missing = [n for n in names if self.row("alchemy", n) is None]
            if not missing:
                break
            slot = self.row("alchemy", "Add Ingredient")
            if slot is None:
                return False
            self.pick(slot["i"])
            pick = self.scroll_to("item_selection", *missing)
            if pick is None:
                return False
            self.pick(pick["i"])
            if self.row("alchemy", pick["label"]) is None:
                return False
        return all(self.row("alchemy", n) is not None for n in names)

    def leave(self) -> bool:
        for _ in range(4):
            menu = loot._menu(self.s)
            if not menu:
                break
            if self.past(menu):
                continue
            out = next((o for o in menu["options"] if o.get("label") == "Exit"), None)
            if menu.get("kind") == "inventory" or out is None:
                return self.close()
            self.pick(out["i"])
        return self.close()


def _held(session: Any, names: list[str]) -> list[int]:
    ingredients = session.magic.ingredients
    counts = belongings._ingredient_counts(session.cur.get("possessions") or {})
    return [sum(n for fid, n in counts.items() if fid in ingredients and ingredients[fid][0] == name)
            for name in names]


def brew(session: Any, query: str | None = None) -> dict[str, Any]:
    """Brew one batch from the best pair carried, until an ingredient runs out."""
    from vibqa.play import preparation

    if session.cur.get("mode") != 1:
        return {"outcome": "menu_opened", "steps": 0, "frames": 0}
    if why := foes.hint(session):
        return {"outcome": "hostile_near", "steps": 0, "frames": 0, "hint": why}
    found = recipes(session, query)
    if not found:
        if tool := preparation.no_mortar(session):
            return {"outcome": "no_mortar", "steps": 0, "frames": 0, "hint": tool.rstrip()}
        stock, note = preparation.batch_size(session), preparation.mates_note(session)
        return {"outcome": "no_batch", "steps": 0, "frames": 0,
                "hint": f"You need {stock} or more of two ingredients that share an effect you "
                        "know. " + preparation.nearest_batch(session) + (
                            f"Your piles wait for a partner: {note}. gather and innkeepers have some."
                            if note else "consult alchemy shows what yours do and where plants grow. "
                            "gather picks them.")}
    makes, pair = found[0]
    names = pair["ingredients"]
    run = _Brew(session)
    made = idle = 0
    outcome = "done"
    # Practice goes on with the next pair until nothing is left or the mind has its gains.
    healing = "Restore Health" in pair["effects"]
    chain = healing or preparation.mind_short(session)
    ui_memory(session).brew_on = chain and not healing  # a batch once begun is used up to the last pair
    earlier: list[dict[str, Any]] = []
    done_before = 0
    if not run.open():
        # onward_try_019 brewed beside a scamp, was told that she had no mortar, and took the map to Chorrol
        # to look for one with hers in the pack.
        outcome = "hostile_near" if any(
            NO_BREWING in str(t).casefold()
            for t in session.cur.get("hud_since") or ()) else "mortar_not_opened"
    while outcome == "done" and made < MOST_POTIONS:
        if made - done_before >= makes or not all(_held(session, names)):
            following = [m for m in recipes(session, query)
                         if healing == ("Restore Health" in m[1]["effects"])
                         and m[1]["ingredients"] != names] if chain and made > done_before and (
                healing or preparation.mind_short(session)) else []
            if not following:
                break
            earlier.append({"brewed": made - done_before, "ingredients": names, "effects": pair["effects"]})
            done_before = made
            makes, pair = following[0]
            names = pair["ingredients"]
        before = _held(session, names)
        if not all(before) or not run.mix(names):
            outcome = "done" if made or not all(before) else "mixture_failed"
            if all(before):
                ui_memory(session).unmixed[tuple(names)] = before
            break
        create = run.row("alchemy", "Create")
        if create is None:
            outcome = "cannot_create"
            break
        run.pick(create["i"])
        if sum(_held(session, names)) < sum(before):
            made, idle = made + 1, 0
        else:
            idle += 1
            if idle >= STUCK:
                outcome = "no_progress"
    ui_memory(session).brew_on = False
    closed = run.leave()
    return {"outcome": outcome if closed else "menu_opened", "steps": run.steps, "frames": run.frames,
            "brewed": made, "effects": pair["effects"], "ingredients": names,
            **({"before_that": earlier} if earlier else {}),
            **({"hint": foes.hint(session) or "The game allows no brewing while an enemy is after you, and "
                        "one is, out of your sight. Get away from here, then brew."}
               if outcome == "hostile_near" else
               {"hint": "Your mortar is in the pack, but its menu did not open. Nothing was used up: "
                        "brew again."}
               if outcome == "mortar_not_opened" else
               {"hint": "These two would not go into the mortar. Nothing was used up. The next brew takes "
                        "another pair."}
               if outcome == "mixture_failed" else {}),
            "ingredients_left": dict(zip(names, _held(session, names), strict=True))}


def _mend_round(session: Any, percent: int, keep: int = 0) -> dict[str, Any]:
    return field_repair.maintain(session, dict.fromkeys(field_repair._THRESHOLD, percent), limit=60,
                                 whole_round=True, keep=keep)


def mend_worn(session: Any) -> dict[str, Any]:
    """Mend every worn piece that is worth a hammer, without the rest of what `repair` does."""
    return _mend_round(session, field_repair.worn_down(session))


def better_carried(session: Any) -> list[str]:
    """Whole pieces of her kind of armor in the pack that beat what is worn in their slots.

    nat_01_zn had its Iron Shield mended and left it in the pack, a Fur Shield on its arm. The goals went on
    asking for a shield, and it went in and out of that shop five times.

    One set: with everything taken from her, rt_shara_35 put on a Dwarven Helmet and then an Iron one, which
    fills one slot less and beat nothing at all in it."""
    if getattr(session, "apparel", None) is None:
        return []
    pack, mine = holdings.Pack(session), kit.armor(session)
    least = 1.0 if field_repair.has_hammers(session) else field_repair.CALM
    armor = [r for r in pack.rows if r.record and r.record.form_type == "ARMO"]
    worn = [(set(r.record.slot.split("+")), r.record.skill == mine, r.value)
            for r in armor if r.stack.worn]
    out = []
    for r in armor:
        if r.stack.worn or not r.is_best or holdings.is_restricted(session, r.form_id, pack.name(r)):
            continue
        slots = set(r.record.slot.split("+"))
        under = [(places, hers, value) for places, hers, value in worn if places & slots]
        # What she wears over more slots than this one is left to the player.
        if not all(places <= slots for places, _, _ in under):
            continue
        if r.record.skill == mine:
            worn_val = sum(value for _, hers, value in under if hers)
        elif any(hers for _, hers, _ in under):
            continue
        else:
            worn_val = sum(value for _, _, value in under)
        if r.value > least * worn_val:
            out.append(pack.name(r))
    # And the better copy of what she wears.
    return out + [n for n in field_repair.better_copies(session)
                  if n not in out and not holdings.is_restricted(session, name=n)]


def empty_hand(session: Any) -> str | None:
    """The best weapon of the pack when she holds none: hers broke, or all she had was taken and given back.

    rt_shara_35 came out of a dream with her armor back on and the sword in the pack, four decisions away."""
    from vibqa.play import immunity

    if getattr(session, "apparel", None) is None or immunity.in_hand(session.cur):
        return None
    return next((a.name for a in holdings.arms(session)), None)


def practice_blade(session: Any) -> tuple[str, str] | None:
    """(ID, name) of the weak blade carried to train with, broken or not. None when it is the only one, or
    when no blow gains her anything any more."""
    from vibqa.play import preparation

    if not preparation.active(getattr(session, "goal", None)) or (
            kit.weapon(session) not in leveling.trainable(session)):
        return None
    found = sorted((a.record.rating, a.form, a.name) for a in holdings.arms(session, broken=True)
                   if a.record.skill == kit.weapon(session))
    return found[0][1:] if found and found[0][0] < found[-1][0] else None


def blade_to_mend(session: Any) -> tuple[str, str] | None:
    """The practice blade when it broke. With the sword a foe is dead in three swings, with a rusty dagger in
    thirty, and each one trains the same (nat_01_zzr to zzw went on without it)."""
    tool = practice_blade(session)
    return tool if tool and tool[0] in (getattr(session, "broken_items", None) or ()) else None


def _refused_for_enemies(session: Any, result: dict[str, Any]) -> bool:
    """Whether the game says that enemies are near. The line waits its turn: "Autosaving..." and
    "Quicksaving..." stood before it, and with ten hammers in the pack the plan was told to do without."""
    def said() -> bool:
        return any(NO_REPAIR in str(line) for key in ("hud", "hud_since")
                   for line in session.cur.get(key) or ())

    if said():
        return True
    for _ in range(NEWS if field_repair.has_hammers(session) else 0):
        if session.cur.get("mode") != 1:
            break
        obs = session.step(P.compile_action({"type": "wait", "ms": 500}, session.seq), "repair")
        result["steps"] += 1
        result["frames"] += int(obs.get("frames_run") or 0)
        if said():
            return True
    return False


def repair(session: Any) -> dict[str, Any]:
    """Repair worn gear with carried hammers. It trains Armorer, and so Endurance. At a smith, pay him."""
    if session.cur.get("mode") == 2:
        return smith(session)
    if why := foes.hint(session):
        return {"outcome": "hostile_near", "steps": 0, "frames": 0, "hint": why}
    from vibqa.play import recharge  # it imports this module

    charged = recharge.tend(session)
    broken = {session.name_of(None, f) for f in getattr(session, "broken_items", None) or ()}
    if tool := blade_to_mend(session):
        broken.discard(tool[1])  # mended, but the sword stays in hand
    before, limit = loot._Search(session), field_repair.worn_down(session)
    spare = better_carried(session) if session.cur.get("mode") == 1 else []
    on = before.wear(spare) if spare else []
    # Without a hammer there is no list to open: the change was all of it.
    result = _mend_round(session, limit) if not on or field_repair.has_hammers(session) else {
        "outcome": "complete", "steps": 0, "frames": 0, "repairs": []}
    result["steps"] = result.get("steps", 0) + before.steps
    result["frames"] = result.get("frames", 0) + before.frames
    if result["outcome"] == "hammer_unavailable" and _refused_for_enemies(session, result):
        result.update(outcome="enemies_near", hint=foes.hint(session) or "The game allows no repairs while "
                      "an enemy is after you, and one is, out of your sight. Get away from here first.")
    if result["outcome"] == "no_eligible_gear":
        if on:
            result["outcome"] = "complete"
        else:
            result["hint"] = (f"Everything you wear is at {limit} percent or better. Not worth a hammer: "
                              "ask again after several hard fights, not after each one.")
    most = field_repair.full(session)
    field_repair.mended(session, {r["label"] for r in result.get("repairs") or ()
                                  if r.get("left_list") or (r.get("after") or 0) >= most}, most)
    if result["outcome"] not in ("interrupted", "hammer_unavailable", "enemies_near"):
        field_repair.tried(session)
    # shara_after_069 heard "Everything you wear is at 90 percent" with its enchanted katana in pieces.
    items = (session.cur.get("possessions") or {}).get("items") or ()
    carried = {session.name_of(None, i.get("id")) for i in items}
    left = sorted(broken & carried - {r["label"] for r in result.get("repairs") or ()})
    if left and result["outcome"] in ("complete", "no_eligible_gear"):
        result["hint"] = (f"{', '.join(left)} stays broken: your hammers do not take it. An enchanted piece "
                          "needs Armorer 50. Any smith mends it for gold.")
    if charged:
        result.update({k: result.get(k, 0) + charged[k] for k in ("steps", "frames")})
        if charged["recharged"]:
            result["recharged"] = charged["recharged"]
            if result["outcome"] in ("no_eligible_gear", "hammer_unavailable"):
                result["outcome"] = "complete"
                result.pop("hint", None)
    if on:
        result["put_on"] = on
    mended = [r["label"] for r in result.get("repairs") or () if r["label"] in broken]
    if mended and session.cur.get("mode") == 1:
        run = loot._Search(session)  # the game took it off when it broke
        result["put_on"] = on + run.wear(mended)
        result["steps"] += run.steps
        result["frames"] += run.frames
    return result


def visit_smith(session: Any, option: int) -> dict[str, Any]:
    """Choose Repair in a smith's talk and have the pieces worth it mended, in one action. By hand it was
    eleven decisions, and nat_01_zm closed the list twice without paying."""
    run = loot._Search(session)
    if (picked := run.pick(option)) != "clicked":
        return {"outcome": picked, "steps": run.steps, "frames": run.frames}
    for _ in range(loot.OPEN_WAITS):
        if loot._menu(session).get("kind") == "item_selection":
            break
        run.step(None, "smith_wait")
    from vibqa.play import market, preparation

    shield = preparation.mendable_shield(session)
    out = smith(session, stay=True)
    # They sell too: hammers for the field, and better armor. One stop, one decision.
    barter = next((o for o in loot._menu(session).get("options") or () if o.get("label") == "Barter"), None)
    if out["outcome"] == "done" and barter is not None and any(market.business(
            session, str((loot._menu(session).get("text") or [""])[-1]))):
        shop = market.visit(session, barter["i"])
        out = {**shop, **out, "steps": out["steps"] + shop["steps"], "frames": out["frames"] + shop["frames"]}
    if (shield and any(r["label"] == shield for r in out.get("repairs") or ())
            and loot._menu(session).get("kind") == "dialogue" and _leave_smith(run)):
        out["put_on"] = run.wear([shield])
    return {**out, "steps": out["steps"] + run.steps, "frames": out["frames"] + run.frames}


WAIT_S = 3  # seconds of countdown to look at a time


def wait_until(session: Any, hour: int) -> dict[str, Any]:
    """Wait in the game's own menu until this hour of the day, in one action. A shop that was shut took
    nat_01_zr ten decisions: the menu, the slider, the button and seven looks at the countdown."""
    run = loot._Search(session)
    now = session.cur.get("game_hour")

    def end(outcome: str, **more: Any) -> dict[str, Any]:
        return {"outcome": outcome, "steps": run.steps, "frames": run.frames,
                "game_hour": session.cur.get("game_hour"), **more}

    if session.cur.get("mode") != 1 or not isinstance(now, (int, float)):
        return end("menu_opened")
    if skills._hostiles(session.cur, skills.HOSTILE_NEAR):
        return end("hostile_near")
    if why := foes.hint(session):  # in combat: the game never allowed it
        return end("wait_blocked", hint=why)
    out: dict[str, Any] = {}
    for _ in range(WAITS):
        out = _wait_on(session, run, max(1, math.ceil((hour - session.cur["game_hour"]) % 24 - 0.01)), end)
        if out["outcome"] != "waited" or not (short := out.pop("short", 0)):
            break
        # The game stopped the wait: rt_shara_47 asked for 15 hours, got four, and was told it had been 15.
        out.update(outcome="cut_short", still_to_wait=short,
                   hint="The wait was cut short: somebody may have come to talk to you, or was near.")
        if skills._hostiles(session.cur, skills.HOSTILE_NEAR):
            break
    return out


def _wait_on(session: Any, run: Any, hours: int, end: Callable[..., dict[str, Any]]) -> dict[str, Any]:
    now = session.cur["game_hour"]
    run.step({"type": "press", "key": "wait_menu"}, "wait_open")
    if loot._menu(session).get("kind") != "sleep_wait":
        run.steps += care._close_message(session)
        return end("wait_blocked", hint=foes.no_wait(session))
    put = skills.set_hours(session, hours)
    run.steps += put["steps"]
    run.frames += put["frames"]
    go = next((o for o in loot._menu(session).get("options") or () if o.get("label") == "Wait"), None)
    if put["outcome"] != "set" or go is None:
        run.close()
        return end("wait_unconfirmed")
    out = count_down(session, go["i"])
    run.steps, run.frames = out["steps"] + run.steps, out["frames"] + run.frames
    passed = round(((out.get("game_hour") or now) - now) % 24) or (24 if hours == 24 else 0)
    short = hours - passed if out["outcome"] == "waited" and passed + 1 < hours else 0
    return {**out, "hours": passed or hours, "steps": run.steps, "frames": run.frames,
            **({"short": short} if short else {})}


def count_down(session: Any, option: int) -> dict[str, Any]:
    """Select Wait and let the hours pass. The only button meanwhile is Cancel, which nat_01_zl pressed."""
    run = loot._Search(session)
    outcome = run.pick(option)
    if outcome == "clicked":
        outcome = "menu_opened"
        for _ in range(40):
            if session.cur.get("mode") == 1 and not session.cur.get("fade_lock"):
                outcome = "waited"
                break
            if session.cur.get("mode") == 2 and loot._menu(session).get("kind") not in (None, "sleep_wait"):
                break  # a message: an enemy came, or the player was arrested
            with protocol.hurried(session):
                run.step(None, "waiting", WAIT_S * protocol.SHIM_FPS)
    return {"outcome": outcome, "steps": run.steps, "frames": run.frames,
            "game_hour": session.cur.get("game_hour")}


def smith(session: Any, stay: bool = False) -> dict[str, Any]:
    """In a smith's open Repair list, pay for all that is cheap to mend, the broken shield first.

    The user: a smith costs less than hammers, but some things are very expensive to repair. onward_try_012
    had nothing below 70 percent, so this was not offered. She paid for five pieces with two clicks each."""
    from vibqa.play import preparation

    if not (loot._menu(session).get("repair_service")):
        return {"outcome": "no_smith", "steps": 0, "frames": 0,
                "hint": "This is not a smith's list. Close it: repair then uses your hammers."}
    run = _Brew(session)
    cheap, dear = preparation.mending(session, sound=100)
    names, shield = {n for _, n in cheap + dear}, preparation.mendable_shield(session)
    purse = loot._menu(session)["repair_service"].get("gold") or 0
    most = {magic: preparation.smith_most(session, purse, magic) for magic in (False, True)}
    magic = preparation.enchanted(session)
    paid: list[dict[str, Any]] = []
    left: dict[str, int] = {}
    outcome, tried = "done", set()
    for _ in range(len(names) + 1):
        menu = run.menu()
        if menu.get("kind") != "item_selection" or not menu.get("repair_service"):
            outcome = "menu_changed"
            break
        gold = menu["repair_service"].get("gold") or 0
        rows = [(o["stats"].get("repair_gold"), o) for o in menu["options"]
                if o.get("label") in names - tried and o.get("stats")
                and (o["stats"].get("condition") or 0) < 100]
        rows = [(cost, o) for cost, o in rows if cost is not None]
        left = {o["label"]: cost for cost, o in rows}
        rows = [(cost, o) for cost, o in rows
                if preparation.worth_paying(cost, (o["stats"].get("condition") or 0) / 100,
                                            most[o["label"] in magic])
                and cost <= gold - preparation.SMITH_KEEPS]
        if not rows:
            break
        cost, row = min(rows, key=lambda r: (r[1]["label"] != shield, r[0]))
        tried.add(row["label"])
        if run.pick(row["i"]) != "clicked":
            continue
        ask = run.menu()
        if ask.get("kind") == "message":
            text = " ".join(ask.get("text") or ())
            answer = "Yes" if f" {cost} gold" in text else "No"
            button = next((o for o in ask["options"] if o.get("label") == answer), None)
            if button is None or run.pick(button["i"]) != "clicked":
                outcome = "stuck"
                break
        now = run.menu().get("repair_service") or {}
        if (now.get("gold") if now.get("gold") is not None else gold) < gold:
            paid.append({"label": row["label"], "gold": gold - now["gold"]})
            left.pop(row["label"], None)
    field_repair.mended(session, {r["label"] for r in paid})
    put_on: list[str] = []
    if not stay and shield and any(r["label"] == shield for r in paid) and _leave_smith(run):
        put_on = run.wear([shield])  # the game took it off when it broke
    elif paid:  # back to the talk: they may sell something too
        out = next((o for o in run.menu().get("options") or () if o.get("label") == "Exit"), None)
        if out is not None:
            run.pick(out["i"])
    return {"outcome": outcome, "steps": run.steps, "frames": run.frames, "repairs": paid,
            **({"put_on": put_on} if put_on else {}),
            **({"not_mended": left} if left else {})}


def _leave_smith(run: _Brew) -> bool:
    """Out of the list, then out of the talk. A merchant says goodbye first, and until then there is no
    button: ask_live_03 stood there with new gauntlets in the pack."""
    for _ in range(6):
        if run.s.cur.get("mode") == 1:
            return True
        if skills.waiting_for_dialogue(run.s):
            said = skills.advance_dialogue(run.s)
            run.steps += said.get("waits") or 0
            continue
        menu = loot._menu(run.s)
        out = next((o for o in menu.get("options") or () if o.get("label") in ("Exit", "Goodbye")), None)
        if out is None or run.pick(out["i"]) != "clicked":
            break
        for _ in range(loot.OPEN_WAITS):
            if run.s.cur.get("mode") == 1 or loot._menu(run.s).get("kind") == "dialogue":
                break
            run.step(None, "smith_wait")
    return run.s.cur.get("mode") == 1


TOO_SLOW = ("A point of {} takes well over {} casts by now, minutes for one point: not worth standing here "
            "for. It rises by itself when you use it. A trainer teaches five points a level for gold.")


slow = leveling.slow


def _too_slow(session: Any, skill: str) -> dict[str, Any] | None:
    return {"outcome": "too_slow", "steps": 0, "frames": 0, "casts": 0, "hours": 0, "skill": skill,
            "hint": TOO_SLOW.format(skill, SLOW)} if skill in slow(session) else None


def practice(session: Any) -> dict[str, Any]:
    """Cast one spell and wait out the hours. The self heal until Restoration rises once, or, when all bonuses
    of the level are ready, a spell of an unused major skill until the level is earned.

    A Restoration rank takes 15 to 270 casts, all alike, so it ends at each. Once healing is good enough for
    Kvatch, a spell of Alteration brings the rest of Willpower in a tenth of that and less."""
    if session.cur.get("mode") != 1:
        return {"outcome": "menu_opened", "steps": 0, "frames": 0, "casts": 0, "hours": 0}
    last = leveling.finisher(session) if leveling.finishing(session) else None
    if last:
        out = _cast_spell(session, last, lambda: not leveling.finishing(session))
        if out["outcome"] == "gained":
            out["outcome"] = "level_earned"
            out["hint"] = "The level is earned and its bonuses are fixed. Sleep now: survey bed."
        return out
    mind = leveling.finisher(session, "Intelligence") if leveling.casting(session) else None
    if mind and readiness.practice_room(leveling.current(session)) == 0:
        return _cast_spell(session, mind, lambda: True)
    if readiness.practice_room(leveling.current(session)) == 0:
        return {"outcome": "level_full", "steps": 0, "frames": 0, "casts": 0, "hours": 0,
                "hint": "Willpower already has its full +5 this level. More Restoration now is wasted: raise "
                        "something else, and practice again next level. Brew for Intelligence."}
    if change := leveling.will_spell(session):
        out = _cast_spell(session, change, lambda: not readiness.practice_room(leveling.current(session)))
        if out["outcome"] != "cast_failed":
            return out
        session._will_spell_failed = True  # the heal does it too
    from vibqa.play import preparation

    if stop := _too_slow(session, "Restoration"):
        return stop
    worker = care._Recovery(session)
    worker.small = True  # each cast counts the same
    selected = preparation._heal_selected(session, session.cur.get("possessions") or {})
    if not selected and not worker.pick(False):
        return {"outcome": "no_heal", "steps": worker.steps, "frames": worker.frames, "casts": 0, "hours": 0}
    out = _cast(session, "Restoration", lambda: True)
    out["steps"], out["frames"] = out["steps"] + worker.steps, out["frames"] + worker.frames
    return out


def _cast_spell(session: Any, spell: tuple[str, str], enough: Any) -> dict[str, Any]:
    """`_cast` with this (spell, skill), which is chosen in the Magic menu first."""
    if stop := _too_slow(session, spell[1]):
        return stop
    ok, steps, frames = combat_magic.select(session, spell[0])
    out = _cast(session, spell[1], enough) if ok else {
        "outcome": "cast_failed", "steps": 0, "frames": 0, "casts": 0, "hours": 0}
    return {**out, "steps": out["steps"] + steps, "frames": out["frames"] + frames, "spell": spell[0]}


RESTLESS = ("The game allows no waiting while an enemy is somewhere near. Go on with what you came here for. "
            "Practice once this place is cleared, or when you are back in town anyway.")


def restless(session: Any, obs: dict[str, Any]) -> bool:
    """Practice was cut short here by an enemy out of sight. In four of four cases she left the mine at once,
    with the bandits she had come for still in it, and went back to town to practice."""
    return bool(obs.get("cell_id")) and getattr(session, "_restless", None) == obs.get("cell_id")


def _cast(session: Any, skill: str, enough: Any) -> dict[str, Any]:
    """Cast the selected spell until `skill` has risen and `enough()` says so."""
    with protocol.hurried(session):
        return _cast_on(session, skill, enough)


def _cast_on(session: Any, skill: str, enough: Any) -> dict[str, Any]:
    result: dict[str, Any] = {"outcome": "done", "steps": 0, "frames": 0, "casts": 0, "hours": 0, "gains": 0}

    def end(outcome: str, **extra: Any) -> dict[str, Any]:
        return {**result, "outcome": outcome, "skill": skill, **extra}

    def add(part: dict[str, Any]) -> None:
        for key in ("steps", "frames"):
            result[key] += int(part.get(key) or 0)

    cost = None
    failed, gap, since = 0, CAST_FRAMES, 0  # casts since the last point
    seen: dict[str, int] = {}
    while True:
        obs = session.cur
        if obs.get("mode") != 1:
            return end("menu_opened")
        if skills._hostiles(obs, skills.HOSTILE_NEAR):
            return end("hostile_near")
        mp, hp = obs.get("mp"), obs.get("hp")
        if not isinstance(mp, (int, float)) or not isinstance(hp, (int, float)):
            return end("invalid_sample")
        if cost is None or mp >= cost:
            after, rose, low, poor = _one_cast(session, gap, skill, seen, add)
            if (after.get("hp") or 0) < hp:
                return end("under_attack")
            spent = mp - low
            if rose:
                result["casts"] += 1
                result["gains"] += 1
                since = 0
                if enough():
                    return end("gained")
                cost = max(cost or 0.0, spent + 2.0) if spent > 1.0 else cost
                continue
            if spent > 1.0:
                result["casts"] += 1
                failed, since = 0, since + 1
                cost = max(cost or 0.0, spent + 2.0)  # what came back during the cast
                if since >= SLOW:
                    slow(session).append(skill)
                    return end("too_slow", hint=TOO_SLOW.format(skill, SLOW))
                continue
            if cost is not None and gap < CAST_MOST and not poor:
                gap += CAST_SLOWER
                continue
            if not poor and mp >= ((obs.get("possessions") or {}).get("max_mp") or mp) - 1.0:
                failed += 1  # the first input after a load is swallowed (nat_01_f)
                if failed > 2:
                    return end("cast_failed")
                continue
            cost = mp + 1.0  # not enough magicka for one
        if result["hours"] >= PRACTICE_HOURS:
            return end("done")
        waited = care.wait_hour(session)
        add(waited)
        if waited["outcome"] == "wait_blocked":
            session._restless = session.cur.get("cell_id")
            return end("wait_blocked", hint=RESTLESS)
        if waited["outcome"] not in ("restored", "partial"):
            return end(waited["outcome"], **({"hint": waited["hint"]} if waited.get("hint") else {}))
        result["hours"] += 1


def _one_cast(session: Any, gap: int, skill: str, seen: dict[str, int],
              add: Any) -> tuple[dict, bool, float, bool]:
    """One press and the time it takes: what is seen then, whether the skill rose, the least magicka on the
    way, and whether the game said there was too little.

    The picture is of the cast itself: at the end of it nothing shows any more, and practice looked like
    magicka going down by itself. By then most of a cheap cast has come back, too: shara_after_028 took its
    last one for a lost press, at 109 of 110 magicka, and stopped."""
    turn = protocol.compile_action({"type": "press", "key": "cast"}, session.seq)
    turn.frames = CAST_SHOWN
    rose, poor, low, hp = False, False, math.inf, session.cur.get("hp") or 0
    for kind in ("practice_cast", "practice_cast_end"):
        after = session.step(turn, kind)
        add({"steps": 1, "frames": after.get("frames_run")})
        low = min(low, after.get("mp") or 0.0)
        poor |= any("enough magicka" in str(line).casefold() for line in after.get("hud_since") or ())
        rose |= advancement.gained(after, skill) and _fresh(after, skill, seen)
        if after.get("mode") != 1 or (after.get("hp") or 0) < hp:
            break
        turn = protocol.TurnFile(session.seq, gap - CAST_SHOWN, False, shot=False)
    return after, rose, low, poor


def _fresh(obs: dict[str, Any], skill: str, seen: dict[str, int]) -> bool:
    """The line of a gain stays on the screen for a while. Older shims have no clock: then each one counts."""
    return type(obs.get("world_frame")) is not int or skill in advancement.fresh_gains(obs, seen)


def spar_foe(obs: dict[str, Any], most: float = SPAR_FOE_HP) -> dict[str, Any] | None:
    """The one weak live foe around, if there is exactly one: safe enough to train Block on. `most`: its
    health at most."""
    foes = [r for r in protocol.nearby_raw(obs) if r["hostile"] and not r["dead"] and r["dist"] <= 1500]
    if len(foes) != 1 or not isinstance(foes[0]["hp_base"], (int, float)) or foes[0]["hp_base"] > most:
        return None
    return foes[0]


def _los(obs: dict[str, Any], ref: str) -> Any:
    """Whether the game sees a clear line to this actor: 1, 0, or None when it did not say."""
    return next((n.get("los") for n in obs.get("nearby") or ()
                 if protocol.fmt_id(protocol.parse_hex_id(n.get("ref"))) == ref), None)


def face(session: Any, obs: dict[str, Any], foe: dict[str, Any]) -> tuple[float, list[str], int]:
    """(how far she has to turn, the mouse lines for it, the frames they take) to look at this foe."""
    pitch = math.degrees(math.atan2(
        float(obs["pos"][2]) + skills.EYE_HEIGHT - (foe["pos"][2] + bodies.middle(session, foe, 45.0)),
        max(foe["dist"], 1.0)))
    turn = protocol.bearing_deg(obs["pos"], protocol.yaw_deg_of(obs) or 0.0, foe["pos"])
    dx, dy = protocol.look_counts(
        max(-60.0, min(60.0, turn)),
        max(-30.0, min(30.0, max(bodies.LOOK_UP, min(bodies.LOOK_DOWN, pitch))
                         - (protocol.pitch_deg_of(obs) or 0.0))))
    return turn, *skills._mouse_lines(dx, dy)


SPAR_REACH = 700.0  # from here a foe that means to fight comes by itself


def spar(session: Any, ref: str) -> dict[str, Any]:
    """Face a foe behind the shield and strike nothing, until Block rises or it gets costly.

    A blocked blow is worth 1.25 points and a rank takes about 17 of them. The duel kills a weak foe in two or
    three swings, so Shara went from the tutorial to her first cave without one point of Block."""
    obs, hp0 = session.cur, session.cur.get("hp")
    full = (obs.get("possessions") or {}).get("max_hp") or hp0
    out: dict[str, Any] = {"outcome": "timeout", "steps": 0, "frames": 0, "hp_before": hp0}

    def end(outcome: str, **extra: Any) -> dict[str, Any]:
        if session.cur.get("mode") == 1:  # let go of the shield
            session.step(protocol.TurnFile(session.seq, 2, False, ["0 mouse_button 1 up"]), "spar_lower")
            out["steps"] += 1
        return {**out, "outcome": outcome, "hp_after": session.cur.get("hp"), **extra}

    if not isinstance(hp0, (int, float)) or not isinstance(full, (int, float)):
        return end("invalid_sample")
    if (obs.get("body") or {}).get("weapon_out") != 1:
        session.step(protocol.compile_action({"type": "press", "key": "ready"}, session.seq), "spar_ready")
        out["steps"] += 1
    foe = skills._find(obs, ref)
    if foe and not foe["dead"] and foe["dist"] > SPAR_REACH:
        # A crab at the far end of Cursed Mine had not seen her: she held the shield up for ten seconds and
        # left it alive (nat_01_zzs).
        walk = skills.go_to(session, ref)
        out["steps"] += walk["steps"]
        out["frames"] += walk["frames"]
        foe = skills._find(session.cur, ref)
        if foe and not foe["dead"] and foe["dist"] > SPAR_REACH and not foe["hostile"]:
            return end(walk["outcome"])
    away = 0
    held, hidden = False, 0
    while out["frames"] < SPAR_FRAMES:
        obs = session.cur
        hp = obs.get("hp")
        if obs.get("mode") != 1 or not isinstance(hp, (int, float)) or hp <= 0:
            return end("menu_opened" if obs.get("mode") == 2 else "interrupted")
        if advancement.gained(obs, "Block"):
            return end("gained", skill="Block")
        if not shield_ready(session):
            return end("no_shield", hint="No working shield is on. Attack instead, then repair or buy one.")
        foe = skills._find(obs, ref)
        if foe is None or foe["dead"]:
            return end("foe_gone")
        if hp < SPAR_FLOOR * full:
            return end("health_low", hint="Finish it now with attack, then heal.")
        if len(skills._hostiles(obs, 900.0)) > 1:
            return end("second_foe", hint="Another enemy is here. Fight: attack the nearer one.")
        away = away + 1 if foe["dist"] > 450.0 else 0
        if away > 40:
            return end("foe_keeps_away")
        hidden = hidden + 1 if _los(obs, ref) == 0 else 0
        if hidden > BLOCKED_TICKS:  # nat_01_zg held its shield up to a mine post for a minute
            return end("blocked_view", hint="Something stands between you. Use attack: it steps around.")
        _, lines, n = face(session, obs, foe)
        if not held:
            lines.append("0 mouse_button 1 down")
            held = True
        after = session.step(protocol.TurnFile(
            seq=session.seq, frames=max(SPAR_TICK, n), stop_on_target=False,
            lines=sorted(lines, key=lambda ln: int(ln.split()[0])), keep_buttons=2), "spar_block")
        out["steps"] += 1
        out["frames"] += int(after.get("frames_run") or SPAR_TICK)
        now = after.get("hp")
        if isinstance(now, (int, float)) and hp - now > SPAR_BLOW * full:
            return end("hits_too_hard", hint="Too strong to train on. Kill it with attack.")
    return end("timeout", hint="Still going: spar again to go on, or attack to finish it.")


def shield_ready(session: Any) -> bool:
    """A shield is on. Without one the sword blocks, and blows come through: nat_01_zf went on with a broken
    shield against a ringleader, from 147 health to 28."""
    gear = getattr(session, "apparel", None)
    return gear is None or any(
        i.get("equipped") is True and (p := gear.by_id.get(
            protocol.fmt_id(protocol.parse_hex_id(i.get("id"))) or "")) and "shield" in p.slots()
        for i in (session.cur.get("possessions") or {}).get("items") or ())


BATTLE = 3000.0  # someone else with a weapon out this near is fighting too


def in_battle(obs: dict[str, Any], ref: str) -> bool:
    """Whether others are fighting around her. An enemy busy with somebody else is not marked hostile to her.

    In the plaza of Kvatch shara_after_023 took off her steel three times to train on "a lone weak foe": a
    scamp, a clannfear and a Dremora, with Savlian Matius and his men at their throats."""
    return any(r["armed"] and not r["dead"] and r["ref"] != ref and r["type"] in ("NPC_", "CREA")
               and r["dist"] <= BATTLE for r in protocol.nearby_raw(obs))


def practice_fight(session: Any, ref: str, strict: bool = False) -> bool:
    """Whether this fight is worth drawing out for skill: one weak foe, and health to spare.

    A blow that lands is worth half a point whatever its damage (SKIL data, PlayerCharacter::UseSkill), and a
    Blade rank takes 22 points at 33. That is 44 blows, at three a foe with a longsword. nat_01_w got one
    point from a whole fight, and a Flare took the last blow. A rusty dagger lands four times as many.

    The user: "why does shara_after_041 switch its weapon back and forth before each fight". She fled from the
    shrine of the Mythic Dawn, and each pursuer that came alone was fought with an axe instead of her katana.
    106 such fights with nobody else about gave 11 blows each, and she came out 7 health better. 49 with
    another enemy within JOINS, noticed or not, gave 6 and cost 14."""
    from vibqa.play import immunity, preparation

    full = (session.cur.get("possessions") or {}).get("max_hp") or 0
    foe = spar_foe(session.cur, max(PRACTICE_FOE_HP, WEAK * full)) or {}
    if foe and (foe["base"] in getattr(session, "_dear_foes", ())
                or immunity.proof(session, foe["base"])) or leveling.arm_to_train(session) is None:
        return False
    return bool(preparation.active(getattr(session, "goal", None)) and full and shield_ready(session)
                and foe.get("ref") == ref
                and not combat_memory(session).companions.known  # who goes with her can die meanwhile
                and not in_battle(session.cur, ref) and not foes.company(session, ref, JOINS)
                # Another enemy in the last minute matters before the armor comes off. With it on, the sword
                # is drawn as soon as one is near (practice_over).
                and not (strict and preparation.followed(session, ref))
                and (session.cur.get("hp") or 0) >= LIGHT_HEALTH * full)


WORTH_BLOWS = 10.0  # health of a foe that gives a few blows with a dagger. A Rat has 4: hold the shield


def duel_instead(session: Any, ref: str) -> bool:
    """Fight with the practice weapon rather than only hold the shield: it trains Block and Blade at once.

    Holding the shield first cost a third of her health, and then the sword killed in one blow. That is how
    fourteen foes gave one Blade rank between them (nat_01_zy to zzd)."""
    foe = spar_foe(session.cur) or {}
    blade = (leveling.current(session).get("skills") or {}).get("Blade")
    # To the very goal: at 45 of 46 nat_01_zzzf went back to holding the shield, 43 health a bout.
    return foe.get("ref") == ref and foe["hp_base"] >= WORTH_BLOWS and (
        type(blade) is int and blade < leveling.BLADE_GOAL) and practice_fight(session, ref)


PRACTICE_S = 45.0  # some twenty blows. Then the foe is finished with the good weapon
DEAR = 0.15  # share of health lost before a practice fight is judged by what it costs


def practice_start(obs: dict[str, Any], ref: str) -> tuple[Any, Any]:
    """(her health, its health) as a practice fight begins."""
    return obs.get("hp"), next((r["hp"] for r in protocol.nearby_raw(obs) if r["ref"] == ref), None)


def practice_over(obs: dict[str, Any], ref: str, start: tuple[Any, Any] = (None, None),
                  began: Any = None) -> str | None:
    """Why a practice fight has to turn into a real one. nat_01_x was at 40% health without its armor when two
    more bandits came.

    nat_01_zzzc practiced on a Timber Wolf: 9 health a bite against 1.2 a blow. At 40% it had 34 of its 60
    left, and she ended at 30 of 200. So go by the cost so far of what is left.

    `began`: the frame it began at. rt_life_23 went on for four minutes with a rusty mace, 1.2 a blow, at a
    Dremora of 120 health, thirty steps from the Sigil Stone (AI-658)."""
    full, hp = (obs.get("possessions") or {}).get("max_hp") or 0, obs.get("hp") or 0
    if any(r["hostile"] and not r["dead"] and r["ref"] != ref and r["dist"] <= COMPANY
           for r in protocol.nearby_raw(obs)):
        return "another enemy came"
    if full and hp < TRAIN_HEALTH * full:
        return "hurt"
    if isinstance(began, int) and (obs.get("world_frame") or 0) - began > PRACTICE_S * protocol.SHIM_FPS:
        return "long enough"
    left = practice_start(obs, ref)[1]
    if full and all(isinstance(v, (int, float)) for v in (*start, left)) and start[0] - hp >= DEAR * full:
        lost, dealt = start[0] - hp, max(start[1] - left, 0.1)
        if hp - lost / dealt * left < TRAIN_HEALTH * full:
            return "costs too much"
    return None


def worn_names(session: Any, kinds: str = "both") -> list[str]:
    """What is in use, by name: "both", or the "armor" alone."""
    gear, out = getattr(session, "apparel", None), []
    for item in (session.cur.get("possessions") or {}).get("items") or ():
        fid = protocol.fmt_id(protocol.parse_hex_id(item.get("id"))) or ""
        piece = gear and (gear.by_id.get(fid) or kinds == "both" and gear.weapons.get(fid))
        if piece and item.get("equipped") is True:
            out.append(piece.name)
    return out


def outfit(session: Any) -> list[str]:
    """What to have on after a practice fight: the armor in use now, and the best sword carried. Not the
    weapon in hand: nat_01_y went back to its mace beside a second bandit, was hit, and drew the
    sword again."""
    arm = holdings.main_arm(session)
    return worn_names(session, "armor") + ([arm.name] if arm else [])


def redress(session: Any, before: list[str], during: list[str]) -> list[str]:
    """After a practice fight: put back what was changed for it. nat_01_w spent eight decisions on that.

    What fell off during the fight is broken, so only what was taken off on purpose goes back on."""
    back = [n for n in before if n not in during]
    if not back or session.cur.get("mode") != 1:
        return []  # with enemies near it matters most, and the inventory stops time
    run = loot._Search(session)
    settle(run)
    on = run.wear(back, blunt=True)
    if missing := [n for n in back if n not in on]:
        settle(run)
        on += run.wear(missing, blunt=True)
    return on


def settle(run: Any) -> None:
    """Wait until the last swing is over, or the game refuses: "You cannot change weapons while attacking".
    nat_01_x t1090 kept its mace that way. The action number says when (Codex); the menus do not end it."""
    for _ in range(SETTLE_TICKS):
        if (run.s.cur.get("body") or {}).get("act") in (None, IDLE) or run.s.cur.get("mode") != 1:
            return
        run.step(None, "outfit_wait", 10)


BLOW, REAL_BLOWS = 0.5, 14  # points a blow gives (SKIL data), and what a fight in earnest takes at most
A_MATCH = 0.75  # share of her own full health: a foe with more is one for her best weapon


def spares_the_level(session: Any, ref: str) -> bool:
    """Whether to fight with the lesser weapon because a Blade rank would end the level too early.

    shara_after_041 met five guards at once with a Steel War Axe, her katana in the pack. The axe took 48
    swings for one of them, and he hit her 67 times. So only against one enemy, in good health, and with a
    rank within reach of this fight. Nor against one who is a match for her: rt_life_47 took the axe to a
    Minotaur of 300 health, and it was two minutes until it fell (AI-716)."""
    if (leveling.current(session).get("skills") or {}).get(kit.weapon(session), 0) >= leveling.CAP:
        return False  # it has no next rank
    training = getattr(session, "training", None)
    left = training.points_left(session.saved_stats or {}, kit.weapon(session)) if training else None
    full = (session.cur.get("possessions") or {}).get("max_hp") or 0
    foe = next((r for r in protocol.nearby_raw(session.cur) if r["ref"] == ref), {})
    fit = (session.cur.get("hp") or 0) >= LIGHT_HEALTH * full and (foe.get("hp_base") or 0) <= A_MATCH * full
    dear = foe.get("base") in getattr(session, "_dear_foes", ())  # it cost too much with one of them
    return fit and not dear and (left is None or left <= REAL_BLOWS * BLOW) and (
        not foes.company(session, ref, JOINS))


def lesser_arm(session: Any, ref: str) -> str | None:
    """The skill whose weapon she takes into this fight for what it trains, or for what the other would. It is
    up to `leveling.arm_to_train`: a mace on weak foes when Strength needs more than the major gains left can
    give, or when a Blade gain would end the level too early."""
    level = leveling.plan(leveling.current(session))
    level = level.get("open") or level  # with a level waiting for a bed, gains go to the next one
    trained = leveling.arm_to_train(session)
    # Not in a crowd: nat_01_s fought five with a club, to 29 HP.
    return trained if trained and (practice_fight(session, ref) or level.get("hold")
                                   and spares_the_level(session, ref)) else None


def watch_cost(session: Any, ref: str) -> Any:
    """What tells during a fight with the lesser weapon that it has to be finished with the best one, or None.
    vanilla_new_knight_019 took a club to a bandit to spare the level. The longsword in its pack hit four
    times as hard, and he had two thirds of his health left when it fled."""
    from vibqa.play import immunity

    foe = skills._find(session.cur, ref) or {}
    if immunity.proof(session, foe.get("base")) or not (
            practice_fight(session, ref) or lesser_arm(session, ref)):
        return None
    start, began = practice_start(session.cur, ref), session.cur.get("world_frame")
    return lambda obs: practice_over(obs, ref, start, began)


def ready_weapon(session: Any, ref: str, *, earnest: bool = False) -> str | None:
    """Before a fight, draw the weapon whose skill this level needs. The inventory pauses the game.

    That can be the lesser one: see `lesser_arm`. The best one for everything else, for good once nothing is
    left to gain, and when the fight is in `earnest`: the lesser one was not enough.

    A lone weak foe is fought with the weakest weapon of that skill: see `practice_fight`. For a ghost it is
    silver, whatever the level needs (immunity.py)."""
    from vibqa.play import immunity, preparation

    if not preparation.career(session) or session.cur.get("mode") != 1:
        return None
    if any(held for _, _, held in staffs.carried(session)):
        return None  # she has it in hand to shoot with (ranged.py)
    if immunity.proof(session, (skills._find(session.cur, ref) or {}).get("base")):
        return immunity.draw(session)
    training = not earnest and practice_fight(session, ref)
    skill = not earnest and lesser_arm(session, ref) or kit.weapon(session)
    fit = [a for a in holdings.arms(session) if a.record.skill == skill]  # the best one first
    best = min(fit, key=lambda a: (a.record.rating, a.name)) if fit and training else next(iter(fit), None)
    if best and best.held:
        return None
    # Of the other skill, when that is all she has: batch1_good_038 fought with her fists.
    name = best.name if best else empty_hand(session)
    return name if name and loot._Search(session).wear([name], blunt=True) else None


def foe_distance(obs: dict[str, Any], ref: str) -> float:
    foe = skills._find(obs, ref)
    return foe["dist"] if foe else 0.0


ARMOR_HIT, SWAP_HITS = 1.25, 8  # points a hit gives (SKIL data), and hits to expect of one weak foe


def armor_rank_near(session: Any) -> bool:
    """Whether the hits of one practice fight could raise the armor skill of her kind.

    The user asked why Shara kept changing between chainmail and steel. In 17 such fights at most five blows
    landed on her, and in ten of them the next rank was ten to 37 hits away."""
    if kit.armor(session) in (getattr(session, "_unsaved_gains", None) or ()):
        return False  # it has just risen
    training = getattr(session, "training", None)
    left = training.points_left(session.saved_stats or {}, kit.armor(session)) if training else None
    return left is None or left <= SWAP_HITS * ARMOR_HIT


def ready_armor(session: Any, ref: str) -> dict[str, Any]:
    """Before a fight, the outfit this level needs.

    A hit on a heavy piece trains Heavy Armor, a major skill. With Endurance full it only uses the level up:
    nat_01_s lost one of its five last major gains that way while Strength was still short. So while Strength
    is trained on one weak foe the heavy pieces come off, and light ones take their place where some are
    carried. Only with a Heavy Armor rank in reach: else the steel does no harm.
    Light Armor is a minor skill. For any other fight the heavy ones go back on."""
    from vibqa.play import preparation

    gear = session.apparel
    if not preparation.career(session) or session.cur.get("mode") != 1 or not gear:
        return {}
    level = leveling.plan(leveling.current(session))
    level = level.get("open") or level
    need = level.get("need") or {}
    # Only when each major gain left is needed for Strength. Else one for Heavy Armor is welcome, and the
    # steel stays on. The user asked why nat_01_za fought a bandit in leather gauntlets: for nothing, by then.
    light = (set(need) == {"Strength"} and need["Strength"] >= level.get("majors_left", 0)
             and armor_rank_near(session) and practice_fight(session, ref, strict=True))
    gone = getattr(session, "broken_items", None) or ()
    worn: dict[int, Any] = {}
    spare: dict[tuple[int, bool], Any] = {}  # by slots and kind: a heavy one hides no light one
    suited: set[int] = set()  # the pieces of her kind of armor: "heavy" below, for whoever wears that
    for item in (session.cur.get("possessions") or {}).get("items") or ():
        fid = protocol.fmt_id(protocol.parse_hex_id(item.get("id"))) or ""
        piece = gear.by_id.get(fid)
        if (
            piece is None
            or not piece.base
            or fid in gone
            or holdings.is_restricted(session, fid, piece.name)
        ):
            continue
        hers = kit.suits(session, piece)
        side, key = spare, (piece.mask, hers)
        if item.get("equipped") is True:
            side, key = worn, piece.mask
        if key not in side or piece.base > side[key].base:
            side[key] = piece
        if hers:
            suited.add(id(piece))
    run = loot._Search(session)
    out: dict[str, Any] = {}
    if light:
        heavy = {m: p for m, p in worn.items() if id(p) in suited}
        swap = [p.name for (m, hers), p in spare.items() if not hers and m in heavy]
        bare = [p.name for m, p in heavy.items() if (m, False) not in spare]
        if on := run.wear(swap) if swap else []:
            out["put_on"] = on
        settle(run)
        off = run.take_off(bare) if bare else []
        kept_on = [n for n in bare if n not in off]
        if kept_on and foe_distance(session.cur, ref) > RETRY_CLEAR:
            # "You cannot change weapons while attacking": nat_01_w t983 fought in full steel after that, and
            # Heavy Armor took the gain.
            settle(run)
            off += run.take_off(kept_on)
            kept_on = [n for n in bare if n not in off]
        if off:
            out["took_off"] = off
        if kept_on:
            out["still_on"] = kept_on
    else:
        covered = 0
        for mask, piece in worn.items():
            if id(piece) in suited or not any(hers and (m & mask) for m, hers in spare):
                covered |= mask
        back = [p.name for (m, hers), p in spare.items() if hers and not m & covered]
        for (m, hers), p in spare.items():
            if not hers and not m & covered:
                back.append(p.name)
                covered |= m
        if on := run.wear(back) if back else []:
            out["put_on"] = on
    return out


def mend(session: Any) -> dict[str, Any]:
    """Waiting is blocked: heal by magic and let magicka come back, until healthy or a foe shows.

    nat_01_s asked to wait fourteen times beside enemies it could not see, at up to 97 health missing."""
    out: dict[str, Any] = {"outcome": "done", "steps": 0, "frames": 0, "hp_before": session.cur.get("hp")}
    idle = 0
    while out["frames"] < MEND_FRAMES:
        obs = session.cur
        hp, full = obs.get("hp"), (obs.get("possessions") or {}).get("max_hp")
        if obs.get("mode") != 1 or not isinstance(hp, (int, float)) or not full:
            out["outcome"] = "interrupted"
            break
        if hp >= 0.95 * full:
            out["outcome"] = "restored"
            break
        if skills._hostiles(obs, skills.HOSTILE_NEAR):
            out["outcome"] = "hostile_near"
            break
        healed = care.heal(session)
        rested = care.recover_magicka(session) if healed.get("outcome") != "restored" else {}
        for part in (healed, rested):
            out["steps"] += int(part.get("steps") or 0)
            out["frames"] += int(part.get("frames") or 0)
        idle = idle + 1 if (session.cur.get("hp") or 0) <= hp + 0.5 else 0
        if idle >= 3 or healed.get("outcome") == "unsafe":
            out["outcome"] = healed.get("outcome") or "no_gain"
            break
    return {**out, "hp_after": session.cur.get("hp")}


def weak_shooter(obs: dict[str, Any], ref: str) -> bool:
    """`ref` is weak and shoots, and nothing worse is about: it is alone, or one of a few weak bowmen."""
    from vibqa.play import duel

    ways = {protocol.fmt_id(protocol.parse_hex_id(e.get("ref"))): e.get("strat")
            for e in obs.get("nearby") or ()}
    foe = spar_foe(obs)
    if foe and foe["ref"] == ref:
        return ways.get(ref) in (duel.STRAT_RANGED_WEAPON, 3, 4)
    foes = [r for r in protocol.nearby_raw(obs) if r["hostile"] and not r["dead"] and r["dist"] <= 1500]
    return any(r["ref"] == ref for r in foes) and len(foes) <= BOWMEN and all(
        ways.get(r["ref"]) == duel.STRAT_RANGED_WEAPON and isinstance(r["hp_base"], (int, float))
        and r["hp_base"] <= SPAR_FOE_HP for r in foes)


BOWMEN = 3  # weak ones at a time to run down. Their arrows took 4 of her 182 health in half a minute


def _closed_door(obs: dict[str, Any]) -> str | None:
    """Only a live closed state on the door under the crosshair counts."""
    door = skills._target_ref(obs)
    if door and (obs.get("target") or {}).get("form_type") == 24 and any(
        row.get("ft") == 24 and row.get("open_state") == 3
        and protocol.fmt_id(protocol.parse_hex_id(row.get("ref"))) == door
        for row in obs.get("nearby") or ()
    ):
        return door
    return None


def open_between(session: Any, door: str) -> dict[str, Any]:
    """Open the shut door between us and a foe. Never a locked one, nor one that is a crime to open."""
    out = {"outcome": "refused", "steps": 0, "frames": 0}
    if skills._target_ref(session.cur) != door:
        aimed = skills.go_to(session, door, open_gates=False)  # it may stop early, with the foe so near
        out.update(steps=aimed["steps"], frames=aimed["frames"])
    now = session.cur
    if now.get("mode") != 1 or _closed_door(now) != door:
        return out
    if skills.locked_target(now) == door:
        combat_memory(session).keyed_doors.add(door)
        raw_door = next((r for r in protocol.nearby_raw(now) if r["ref"] == door), None)
        if raw_door and raw_door.get("pos"):
            levers.lock(session, raw_door)
        return out
    if now.get("crime_warning") is not False or skills.is_load_door(session, door):
        return out
    obs = session.step(protocol.compile_action({"type": "activate"}, session.seq), "duel_open_door")
    took = int(obs.get("frames_run") or 0)
    return {"outcome": "opened", "steps": out["steps"] + 1, "frames": out["frames"] + took}


def around(session: Any, strike: Any, ref: str | None = None) -> dict[str, Any]:
    """Fight on after clearing what stands between the two: open a shut door, or step to the side of anything
    else, first left, then right."""
    out = strike()
    steps = frames = 0
    sides, opened = iter(("left", "right", "right", "left")), set()
    while session.cur.get("mode") == 1:
        side = None
        if out.get("outcome") == "door_shut" and out["blocked_by"] not in opened:
            opened.add(out["blocked_by"])
            done = open_between(session, out["blocked_by"])
            steps, frames = steps + done["steps"], frames + done["frames"]
            if done["outcome"] != "opened":
                break
        elif out.get("outcome") != "blocked_view" or (side := next(sides, None)) is None:
            break
        for way, ms in ((side, 900), ("forward", 400)) if side else ():
            obs = session.step(protocol.compile_action(
                {"type": "move", "dir": way, "ms": ms, "stop_on_target": False}, session.seq), "duel_around")
            steps, frames = steps + 1, frames + int(obs.get("frames_run") or 0)
            if way == side and (ref is None or _los(session.cur, ref) != 0 or session.cur.get("mode") != 1):
                break  # in sight again: no blind step toward it, another may have come (Codex)
        again = strike()
        out = {**again, **{k: (out.get(k) or 0) + (again.get(k) or 0) for k in ("steps", "frames", "swings")}}
    if out.get("outcome") == "door_shut":
        out = {**out, "outcome": "closed_door", "hint": (
            "A shut door stands between you and this enemy, and it was not opened: it is locked, not yours "
            "to open, or out of reach. Unlock it, go around, or leave the enemy there.")}
    if out.get("outcome") == "blocked_view":
        out = {**out, "outcome": "stuck", "hint": "Something stands between you and this enemy, and stepping "
                                                  "aside did not help. Go around it or leave. Behind a door "
                                                  "it cannot reach you either: heal, or go on."}
    return {**out, "steps": (out.get("steps") or 0) + steps, "frames": (out.get("frames") or 0) + frames}


def charge(session: Any, ref: str) -> dict[str, Any]:
    """Run at a foe along the cell's own paths, planned anew at every step, as the game's people do.

    nat_01_n stood in a pit under a bowman with 12 health left on the ramp above. Six path nodes led to him,
    and the duel hid from his arrows instead."""
    from vibqa.play import duel

    out: dict[str, Any] = {"outcome": "timeout", "steps": 0, "frames": 0}
    full = (session.cur.get("possessions") or {}).get("max_hp") or session.cur.get("hp") or 1.0
    stuck, last = 0, None
    bumps, last_door = 0, None
    while out["frames"] < CHARGE_FRAMES:
        obs = session.cur
        foe, pos, hp = skills._find(obs, ref), obs.get("pos"), obs.get("hp")
        if obs.get("mode") != 1 or not pos or not isinstance(hp, (int, float)):
            return {**out, "outcome": "interrupted"}
        if foe is None or foe["dead"]:
            return {**out, "outcome": "foe_gone"}
        if hp < CHARGE_FLOOR * full:
            return {**out, "outcome": "hp_low"}
        if foe["dist"] <= STRIKE and abs(foe["pos"][2] - pos[2]) <= 100.0:
            return {**out, "outcome": "reached"}
        grid = skills.nav_for(session, obs)
        # A new way at every step begins at the nearest node, and that may lie behind. rt_shara_20 ran to and
        # fro for 11 s beside one while two Dremora beat her friends (AI-619).
        route = duel._ahead([*near.route(grid, list(pos), foe["pos"], []), list(foe["pos"])],
                            list(pos)) if grid is not None else []
        while route and math.dist(route[0][:2], pos[:2]) < 60.0:
            route.pop(0)
        turn = protocol.bearing_deg(pos, protocol.yaw_deg_of(obs) or 0.0, route[0] if route else foe["pos"])
        stuck = stuck + 1 if last and math.dist(last, pos) < 8.0 and abs(turn) < 45.0 else 0
        # nat_01_r t87: 356 steps against one Wood Door. Leave the choice to the player.
        door = _closed_door(obs)
        bumps = bumps + 1 if stuck and door and door == last_door else 0
        last_door = door
        if door and bumps >= 3:
            locked = skills.locked_target(obs) == door
            hint = "Choose another route."
            if not locked and obs.get("crime_warning") is False and not skills.is_load_door(session, door):
                hint = "If still unlocked and free of a crime warning, activate the door once or go around."
            return {**out, "outcome": "locked_door" if locked else "closed_door",
                    "blocked_by": door, "hint": hint}
        hop = stuck > 0 and stuck % 4 == 0
        if hop and edges.stopped(session):
            return {**out, "outcome": "stuck", "hint": edges.HINT}  # a hop would lead over that edge
        last = list(pos)
        step = skills.unstuck_step(session.seq, stuck // 4 % 3) if hop else skills.walk_step(
            session.seq, turn)
        after = session.step(step, "charge")
        out["steps"] += 1
        out["frames"] += int(after.get("frames_run") or 10)
    return out


def run_down(session: Any, ref: str, fight: Any) -> dict[str, Any]:
    """Charge and fight a lone shooter until one of them is done."""
    chased = ui_memory(session).run_down
    chased.add(ref)
    result: dict[str, Any] = {}
    steps = frames = ran_steps = 0
    try:
        for _ in range(CHARGES):
            ran = charge(session, ref)
            steps, frames, ran_steps = steps + ran["steps"], frames + ran["frames"], ran_steps + ran["steps"]
            if ran["outcome"] not in ("reached", "timeout"):
                # The last word counts: low health after a fight that timed out is what to act on.
                result = {**result, **ran}
                break
            result = fight()
            steps, frames = steps + result.get("steps", 0), frames + result.get("frames", 0)
            if result.get("outcome") not in ("timeout", "stuck", "wrong_floor", "out_of_reach"):
                break
    finally:
        chased.discard(ref)
    return {**result, "steps": steps, "frames": frames, "ran": ran_steps}
