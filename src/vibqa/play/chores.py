"""Whole chores as one action: brew a batch, repair what is worn (AI-364).

A potion takes five menu steps, so twenty by hand cost about a hundred model decisions, every one of them the
same. The player decides that it is time to brew and what for; this does the clicking.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import (
    advancement,
    belongings,
    care,
    field_repair,
    leveling,
    loot,
    protocol,
    readiness,
    skills,
)

MOST_POTIONS = 40  # per action, so the player regains control
STUCK = 3  # potions in a row that used nothing up
CAST_FRAMES = 150  # a heal's animation; its magicka goes about 40 frames in
PRACTICE_HOURS = 12  # per action
SPAR_FRAMES = 3600  # a minute behind the shield per action
SPAR_TICK = 15
SPAR_FLOOR = 0.5  # share of full health at which the foe is finished instead
SPAR_BLOW = 0.12  # a single blow through the shield costing more than this share: too strong to train on
SPAR_FOE_HP = 80.0
CHARGE_FRAMES = 900  # 15 s of running at a shooter
CHARGE_FLOOR = 0.35  # share of full health below which the run is given up
CHARGES = 4  # it runs too: run it down again this often
STRIKE = 220.0
SWINGING, SETTLE_TICKS = (2, 3), 12  # the player's own action: attack, and its follow-through
RETRY_CLEAR = 350.0  # a foe nearer than this leaves no time to try the change of clothes again
LIGHT_HEALTH = 0.8  # share of full health needed to fight a weak foe without the heavy pieces
MEND_FRAMES = 18000  # five minutes of healing by magic
TRAIN_HEALTH = 0.6  # below this share of full health a practice fight turns into a real one
COMPANY = 1200.0  # so does another enemy this near


def recipes(session: Any, query: str | None = None) -> list[tuple[int, dict[str, Any]]]:
    """(potions it makes, pair) for each full batch carried, healing first. `query` keeps one effect."""
    from vibqa.play import preparation

    found = preparation._batches(session, session.cur.get("possessions") or {})
    want = (query or "").strip().casefold()
    return [m for m in found if not want or any(want in e.casefold() for e in m[1]["effects"])]


class _Brew(loot._Search):
    """The mortar's menus. Every step reads the menu again and gives up on anything unexpected."""

    def menu(self) -> dict[str, Any]:
        for _ in range(loot.OPEN_WAITS):
            menu = loot._menu(self.s)
            if [o.get("label") for o in menu.get("options") or ()] == ["Continue"]:
                self.pick(menu["options"][0]["i"])  # the one-time alchemy tutorial (nat_01_h)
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

    def scroll_to(self, kind: str, label: str) -> dict[str, Any] | None:
        for _ in range(12):
            if (row := self.row(kind, label)) is not None:
                return row
            down = self.row(kind, "Scroll down")
            if down is None or self.pick(down["i"]) not in ("scrolled", "clicked"):
                return None
        return None

    def open(self) -> bool:
        self.step({"type": "press", "key": "inventory"}, "brew_open")
        tab = self.row("inventory", "Alchemy tab")
        if tab is not None:
            self.pick(tab["i"])
        for _ in range(12):
            menu = self.menu()
            if menu.get("kind") == "alchemy":
                return True
            if menu.get("kind") != "inventory":
                return False
            rows = menu["options"]
            mortar = next((o for o in rows if "mortar" in str(o.get("label", "")).casefold()), None)
            row = mortar or next((o for o in rows if o.get("label") == "Scroll down"), None)
            if row is None or self.pick(row["i"]) not in ("clicked", "scrolled"):
                return False
        return False

    def mix(self, names: list[str]) -> bool:
        """Put each ingredient in a slot, unless the last potion left it there."""
        for name in names:
            if self.row("alchemy", name) is not None:
                continue
            slot = self.row("alchemy", "Add Ingredient")
            if slot is None:
                return False
            self.pick(slot["i"])
            pick = self.scroll_to("item_selection", name)
            if pick is None:
                return False
            self.pick(pick["i"])
            if self.row("alchemy", name) is None:
                return False
        return True

    def leave(self) -> bool:
        for _ in range(4):
            menu = loot._menu(self.s)
            if not menu:
                break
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
    if skills._hostiles(session.cur, skills.HOSTILE_NEAR):
        return {"outcome": "hostile_near", "steps": 0, "frames": 0}
    found = recipes(session, query)
    if not found:
        stock = preparation.batch_size(session)
        return {"outcome": "no_batch", "steps": 0, "frames": 0,
                "hint": f"You need a mortar and {stock} or more of two ingredients that share an effect you "
                        "know. consult alchemy shows what yours do and where plants grow. gather picks them."}
    makes, pair = found[0]
    names = pair["ingredients"]
    run = _Brew(session)
    made = idle = 0
    outcome = "done"
    if not run.open():
        outcome = "no_mortar"
    while outcome == "done" and made < min(makes, MOST_POTIONS):
        before = _held(session, names)
        if not all(before) or not run.mix(names):
            outcome = "done" if made or not all(before) else "mixture_failed"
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
    closed = run.leave()
    return {"outcome": outcome if closed else "menu_opened", "steps": run.steps, "frames": run.frames,
            "brewed": made, "effects": pair["effects"], "ingredients": names,
            "ingredients_left": dict(zip(names, _held(session, names), strict=True))}


def repair(session: Any) -> dict[str, Any]:
    """Repair worn gear with carried hammers. It trains Armorer, and so Endurance."""
    if skills._hostiles(session.cur, skills.HOSTILE_NEAR):
        return {"outcome": "hostile_near", "steps": 0, "frames": 0}
    broken = {session.name_of(None, f) for f in getattr(session, "broken_items", None) or ()}
    # Every point restored is practice, so anything below full is worth a hammer.
    result = field_repair.maintain(session, dict.fromkeys(field_repair._THRESHOLD, 100), limit=60,
                                   whole_round=True)
    mended = [r["label"] for r in result.get("repairs") or () if r["label"] in broken]
    if mended and session.cur.get("mode") == 1:
        run = loot._Search(session)  # the game took it off when it broke
        result["put_on"] = run.wear(mended)
        result["steps"] += run.steps
        result["frames"] += run.frames
    return result


def practice(session: Any) -> dict[str, Any]:
    """Cast the known self heal and wait out the hours, until Restoration rises once.

    A rank takes 15 to 140 casts, all alike. It ends at each rank because only the save shows how many gains
    the level still has room for."""
    result: dict[str, Any] = {"outcome": "done", "steps": 0, "frames": 0, "casts": 0, "hours": 0}

    def end(outcome: str, **extra: Any) -> dict[str, Any]:
        return {**result, "outcome": outcome, **extra}

    def add(part: dict[str, Any]) -> None:
        for key in ("steps", "frames"):
            result[key] += int(part.get(key) or 0)

    if session.cur.get("mode") != 1:
        return end("menu_opened")
    if readiness.practice_room(leveling.current(session)) == 0:
        return end("level_full", hint="Willpower already has its full +5 this level. More Restoration now is "
                                      "wasted: raise something else, and practice again next level.")
    worker = care._Recovery(session)
    from vibqa.play import preparation

    if not preparation._heal_selected(session, session.cur.get("possessions") or {}):
        spell = worker.pick(False)
        add({"steps": worker.steps, "frames": worker.frames})
        if not spell:
            return end("no_heal")
    cost = None
    failed = 0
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
            turn = protocol.compile_action({"type": "press", "key": "cast"}, session.seq)
            turn.frames = CAST_FRAMES
            after = session.step(turn, "practice_cast")
            add({"steps": 1, "frames": after.get("frames_run")})
            if (after.get("hp") or 0) < hp:
                return end("under_attack")
            if advancement.gained(after, "Restoration"):
                result["casts"] += 1
                return end("gained", skill="Restoration")
            spent = mp - (after.get("mp") or 0.0)
            if spent > 1.0:
                result["casts"] += 1
                cost = max(cost or 0.0, spent + 2.0)  # what came back during the cast
                continue
            if cost is None and mp >= ((obs.get("possessions") or {}).get("max_mp") or mp):
                failed += 1  # the first input after a load is swallowed (nat_01_f)
                if failed > 2:
                    return end("cast_failed")
                continue
            cost = mp + 1.0  # not enough magicka for one
        if result["hours"] >= PRACTICE_HOURS:
            return end("done")
        waited = care.wait_hour(session)
        add(waited)
        if waited["outcome"] not in ("restored", "partial"):
            return end(waited["outcome"], **({"hint": waited["hint"]} if waited.get("hint") else {}))
        result["hours"] += 1


def spar_foe(obs: dict[str, Any]) -> dict[str, Any] | None:
    """The one weak live foe around, if there is exactly one: safe enough to train Block on."""
    foes = [r for r in protocol.nearby_raw(obs) if r["hostile"] and not r["dead"] and r["dist"] <= 1500]
    if len(foes) != 1 or not isinstance(foes[0]["hp_base"], (int, float)) or foes[0]["hp_base"] > SPAR_FOE_HP:
        return None
    return foes[0]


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
    away = 0
    held = False
    while out["frames"] < SPAR_FRAMES:
        obs = session.cur
        hp = obs.get("hp")
        if obs.get("mode") != 1 or not isinstance(hp, (int, float)) or hp <= 0:
            return end("menu_opened" if obs.get("mode") == 2 else "interrupted")
        if advancement.gained(obs, "Block"):
            return end("gained", skill="Block")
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
        flat = max(foe["dist"], 1.0)
        pitch = math.degrees(math.atan2(
            float(obs["pos"][2]) + skills.EYE_HEIGHT - (foe["pos"][2] + 45.0), flat))
        turn = protocol.bearing_deg(obs["pos"], protocol.yaw_deg_of(obs) or 0.0, foe["pos"])
        dx, dy = protocol.look_counts(
            max(-60.0, min(60.0, turn)),
            max(-30.0, min(30.0, max(-35.0, min(35.0, pitch)) - (protocol.pitch_deg_of(obs) or 0.0))))
        lines, n = skills._mouse_lines(dx, dy)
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


def practice_fight(session: Any, ref: str) -> bool:
    """Whether this fight is worth drawing out for skill: one weak foe, and health to spare.

    A blow that lands is worth half a point whatever its damage (SKIL data, PlayerCharacter::UseSkill), and a
    Blade rank takes 22 points at 33. That is 44 blows, at three a foe with a longsword. nat_01_w got one
    point from a whole fight, and a Flare took the last blow. A rusty dagger lands four times as many."""
    from vibqa.play import preparation

    full = (session.cur.get("possessions") or {}).get("max_hp") or 0
    return bool(preparation.active(getattr(session, "goal", None)) and full
                and (spar_foe(session.cur) or {}).get("ref") == ref and not preparation.followed(session, ref)
                and (session.cur.get("hp") or 0) >= LIGHT_HEALTH * full)


def practice_over(obs: dict[str, Any], ref: str) -> str | None:
    """Why a practice fight has to turn into a real one. nat_01_x was at 40% health without its armor when two
    more bandits came."""
    full, hp = (obs.get("possessions") or {}).get("max_hp") or 0, obs.get("hp") or 0
    if any(r["hostile"] and not r["dead"] and r["ref"] != ref and r["dist"] <= COMPANY
           for r in protocol.nearby_raw(obs)):
        return "another enemy came"
    return "hurt" if full and hp < TRAIN_HEALTH * full else None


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
    gear, swords = getattr(session, "apparel", None), []
    broken = getattr(session, "broken_items", None) or ()
    for item in (session.cur.get("possessions") or {}).get("items") or ():
        fid = protocol.fmt_id(protocol.parse_hex_id(item.get("id"))) or ""
        arm = gear.weapons.get(fid) if gear else None
        if arm and arm.skill == "Blade" and not arm.two_handed and fid not in broken:
            swords.append((arm.rating, arm.name))
    return worn_names(session, "armor") + ([max(swords)[1]] if swords else [])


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
        if (run.s.cur.get("body") or {}).get("act") not in SWINGING or run.s.cur.get("mode") != 1:
            return
        run.step(None, "outfit_wait", 10)


def ready_weapon(session: Any, ref: str) -> str | None:
    """Before a fight, draw the weapon whose skill this level needs. The inventory pauses the game.

    A mace on weak foes when Strength needs more than the major gains left can give, or when a Blade gain
    would end the level too early. The sword for everything else: it hits harder.

    A lone weak foe is fought with the weakest weapon of that skill: see `practice_fight`."""
    from vibqa.play import preparation

    if not preparation.active(getattr(session, "goal", None)) or session.cur.get("mode") != 1:
        return None
    level = leveling.plan(leveling.current(session))
    level = level.get("open") or level  # with a level waiting for a bed, gains go to the next one
    training = practice_fight(session, ref)  # not in a crowd: nat_01_s fought five with a club, to 29 HP
    skill = level.get("weapon", "Blade") if training or level.get("hold") else "Blade"
    catalog, broken = session.apparel, getattr(session, "broken_items", None) or ()
    best: tuple[float, str, bool] | None = None
    for item in (session.cur.get("possessions") or {}).get("items") or ():
        fid = protocol.fmt_id(protocol.parse_hex_id(item.get("id"))) or ""
        weapon = catalog.weapons.get(fid) if catalog else None
        if weapon and weapon.skill == skill and not weapon.two_handed and fid not in broken:
            row = (weapon.rating, weapon.name, item.get("equipped") is True)
            best = row if best is None else (min if training else max)(best, row)
    if best is None or best[2]:
        return None
    run = loot._Search(session)
    return best[1] if run.wear([best[1]], blunt=True) else None


def foe_distance(obs: dict[str, Any], ref: str) -> float:
    foe = skills._find(obs, ref)
    return foe["dist"] if foe else 0.0


def ready_armor(session: Any, ref: str) -> dict[str, Any]:
    """Before a fight, the outfit this level needs.

    A hit on a heavy piece trains Heavy Armor, a major skill. With Endurance full it only uses the level up:
    nat_01_s lost one of its five last major gains that way while Strength was still short. So while Strength
    is trained on one weak foe the heavy pieces come off, and light ones take their place where some are
    carried.
    Light Armor is a minor skill. For any other fight the heavy ones go back on."""
    from vibqa.play import preparation

    gear = session.apparel
    if not preparation.active(getattr(session, "goal", None)) or session.cur.get("mode") != 1 or not gear:
        return {}
    level = leveling.plan(leveling.current(session))
    level = level.get("open") or level
    need = level.get("need") or {}
    light = "Strength" in need and "Endurance" not in need and practice_fight(session, ref)
    gone = getattr(session, "broken_items", None) or ()
    worn: dict[int, Any] = {}
    spare: dict[tuple[int, bool], Any] = {}  # by slots and weight class: a heavy one hides no light one
    for item in (session.cur.get("possessions") or {}).get("items") or ():
        fid = protocol.fmt_id(protocol.parse_hex_id(item.get("id"))) or ""
        piece = gear.by_id.get(fid)
        if piece is None or not piece.base or fid in gone:
            continue
        side, key = spare, (piece.mask, piece.heavy)
        if item.get("equipped") is True:
            side, key = worn, piece.mask
        if key not in side or piece.base > side[key].base:
            side[key] = piece
    run = loot._Search(session)
    out: dict[str, Any] = {}
    if light:
        heavy = {m: p for m, p in worn.items() if p.heavy}
        swap = [p.name for (m, _), p in spare.items() if not p.heavy and m in heavy]
        bare = [p.name for m, p in heavy.items() if (m, False) not in spare]
        if on := run.wear(swap) if swap else []:
            out["put_on"] = on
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
            covered |= mask if piece.heavy else 0
        back = [p.name for (m, _), p in spare.items() if p.heavy and not m & covered]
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


def lone_shooter(obs: dict[str, Any], ref: str) -> bool:
    """`ref` is the only live foe about, weak, and fights with a bow or spells."""
    from vibqa.play import duel

    foe = spar_foe(obs)
    raw = next((e for e in obs.get("nearby") or ()
                if protocol.fmt_id(protocol.parse_hex_id(e.get("ref"))) == ref), {})
    return bool(foe and foe["ref"] == ref and raw.get("strat") in (duel.STRAT_RANGED_WEAPON, 3, 4))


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


def charge(session: Any, ref: str) -> dict[str, Any]:
    """Run at a foe along the cell's own paths, planned anew at every step, as the game's people do.

    nat_01_n stood in a pit under a bowman with 12 health left on the ramp above. Six path nodes led to him,
    and the duel hid from his arrows instead."""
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
        route = skills._route(grid, list(pos), foe["pos"], []) if grid is not None else []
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
        last = list(pos)
        step = skills.unstuck_step(session.seq, stuck // 4 % 3) if stuck and stuck % 4 == 0 else (
            skills.walk_step(session.seq, turn))
        after = session.step(step, "charge")
        out["steps"] += 1
        out["frames"] += int(after.get("frames_run") or 10)
    return out


def run_down(session: Any, ref: str, fight: Any) -> dict[str, Any]:
    """Charge and fight a lone shooter until one of them is done."""
    chased = session.__dict__.setdefault("_run_down", set())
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
