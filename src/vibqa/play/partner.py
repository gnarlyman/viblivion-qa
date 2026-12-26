"""Sparring with a creature she summons herself (AI-396).

A Blade rank takes some 64 blows that land, and a weak enemy lasts for three or four. So two characters
got eleven ranks each in nine hours, most of it on the way from one fight to the next, and Blade was what
kept them from Kvatch. A summoned Skeleton stands in front of her wherever she is alone: it takes blows, turns
on her after the third, and then gives the shield a blow every 1.6 seconds (spar_test_001, spar_test_002).

The game counts a blow that lands as 0.5 points of Blade, a blocked one as 1.25 of Block, and the cast as 6.0
of Conjuration.
"""

from __future__ import annotations

import math
import mmap
import struct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import (
    advancement,
    care,
    chores,
    combat_magic,
    duel_notice,
    kit,
    leveling,
    navguide,
    protocol,
    skills,
)
from vibqa.play import esm_names as E

_RANKS = (0, 25, 50, 75, 100)  # Conjuration each class of spell needs
_SPELL, _ABILITY = 0, 4  # SPIT types
_IMMUNE = b"RSNW"  # Resist Normal Weapons
CAST_POINTS = 6.0
ALONE = 2500.0  # nobody this near: a guard would join in, and people would be in the way
MOST_FRAMES = 6 * 3600  # per action, so the player regains control
HURT = 0.55  # share of full health at which she sees to herself first
TOO_STRONG = 0.06  # share of full health: a creature that hits harder than this is no training partner
STRIKE_FRAMES = 40
# It keeps 120 to 140 away once it fights back, and the distance is to its middle. Up to 110 every blow
# landed (spar_test_005). So she tries from REACH, and comes nearer than a blow that missed, down to CLOSE.
REACH, CLOSE, NEARER = 140.0, 105.0, 8.0
MISSES = 40  # steps without a blow that landed
FELT, THROUGH = 0.5, 0.02  # a blocked blow costs her more than this, and less than this share of full health
NO_SHOW = 3  # casts that brought nothing
NOTICES = 8  # of a new rank in a skill, closed on the way
STILL, GAIN = 8, 2.0  # steps toward it that each bring her less than this many units nearer: she is caught
NO_ROOM = 400.0  # and near that spot she does not try again
ELSEWHERE = ("people_near", "no_room")  # what a walk mends
APART, MARGIN, WALKS = 8000.0, 500.0, 3  # how far she walks to be alone, by how much, and how often


@dataclass(frozen=True)
class Partner:
    spell: str  # form ID
    name: str  # of the spell
    creature: str
    health: int
    damage: int
    cost: int  # magicka, before skill makes it cheaper
    seconds: int
    rank: int  # Conjuration it needs


def load(master: Path) -> dict[str, Partner]:
    """Every spell that summons a creature she can train on: spell form ID to the creature's numbers."""
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[str, Partner]:
    summons: dict[bytes, int] = {}
    creatures: dict[int, tuple[str, int, int, list[int]]] = {}
    spells: dict[int, tuple[str, tuple[int, int, int], list[bytes]]] = {}
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records({b"MGEF", b"CREA", b"SPEL"}, buf, 0, len(buf)):
                pairs = list(E._subrecords(data))
                subs = dict(pairs)
                name, raw = E._zstr(subs.get(b"FULL", b"")), subs.get(b"DATA", b"")
                if kind == b"MGEF" and len(raw) >= 12:
                    summons[bytes(subs.get(b"EDID", b"")[:4])] = struct.unpack_from("<I", raw, 8)[0]
                elif kind == b"CREA" and len(raw) >= 12:
                    health, _, damage = struct.unpack_from("<HHH", raw, 6)
                    creatures[fid] = name, health, damage, [
                        struct.unpack("<I", v)[0] for tag, v in pairs if tag == b"SPLO" and len(v) == 4]
                elif kind == b"SPEL" and len(subs.get(b"SPIT", b"")) >= 12:
                    spells[fid] = name, struct.unpack_from("<III", subs[b"SPIT"]), [
                        bytes(v) for tag, v in pairs if tag == b"EFIT" and len(v) >= 16]

    def fair(known: list[int]) -> bool:
        """It fights with its hands alone, and a plain sword hurts it. A Scamp throws fire, a Ghost feels
        nothing, and one Zombie in four carries a disease."""
        return all(s in spells and spells[s][1][0] == _ABILITY
                   and all(e[:4] != _IMMUNE for e in spells[s][2]) for s in known)

    out = {}
    for fid, (name, (kind, cost, level), effects) in spells.items():
        foe = creatures.get(summons.get(effects[0][:4], 0)) if len(effects) == 1 else None
        if kind == _SPELL and name and foe and foe[1] and effects[0][:1] == b"Z" and level < len(_RANKS) and (
                fair(foe[3])):
            key = f"{fid:08X}"
            out[key] = Partner(key, name, foe[0], foe[1], foe[2], cost,
                               struct.unpack_from("<I", effects[0], 12)[0], _RANKS[level])
    return out


def price(partner: Partner, conjuration: int) -> float:
    """Magicka for one cast (fMagicCasterSkillCostBase 1.4, fMagicCasterSkillCostMult 0.012)."""
    return partner.cost * (1.4 - 0.012 * min(100, conjuration))


def wanted(session: Any) -> set[str]:
    """The skills to train on it now, by the plan of this level. Empty when nothing is gained by it."""
    saved = leveling.current(session)
    level = leveling.plan(saved)
    if level.get("state") != "building":
        return set()  # an earned level is slept on first
    out, need = set(), level["need"]
    if "Endurance" in need and chores.shield_ready(session):
        out.add("Block")
    mine = kit.weapon(session)
    blade = (saved.get("skills") or {}).get(mine)
    if level["hold"]:
        if "Strength" in need and _arm(session, "Blunt"):
            out.add("Blunt")
    elif type(blade) is int and blade < leveling.BLADE_GOAL or "Strength" in need:
        out.add(level["weapon"] if _arm(session, level["weapon"]) else mine)
    return {s for s in out if s == "Block" or _arm(session, s)}


def _arm(session: Any, skill: str) -> str | None:
    """The weakest one-handed weapon of this skill she carries: it takes the most blows to kill with."""
    gear, broken = getattr(session, "apparel", None), getattr(session, "broken_items", None) or ()
    best = None
    for item in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ():
        fid = protocol.fmt_id(protocol.parse_hex_id(item.get("id"))) or ""
        arm = gear.weapons.get(fid) if gear else None
        if arm and arm.skill == skill and not arm.two_handed and fid not in broken:
            best = min(best or (arm.damage, arm.name), (arm.damage, arm.name))
    return best[1] if best else None


def choose(session: Any, want: set[str]) -> Partner | None:
    """The summon spell to train with. For the sword the creature that takes the most blows for its magicka,
    for the shield alone the one that stays longest."""
    book = (getattr(session, "cur", None) or {}).get("possessions") or {}
    known = getattr(session, "partners", None) or {}
    rank = (leveling.current(session).get("skills") or {}).get("Conjuration") or 0
    most, full = book.get("max_mp") or 0, book.get("max_hp") or 0
    fit = [p for row in book.get("spells") or ()
           if (p := known.get(protocol.fmt_id(protocol.parse_hex_id(row.get("id"))) or ""))
           and rank >= p.rank and price(p, rank) <= most and p.damage <= TOO_STRONG * full]
    blows = bool(want - {"Block"})
    return max(fit, key=lambda p: ((p.health if blows else p.seconds) / p.cost, p.spell), default=None)


def _uses_up(session: Any) -> bool:
    """With no major gain to spare in this level: would one more cast raise Conjuration?"""
    saved = leveling.current(session)
    if not leveling.plan(saved).get("hold"):
        return False
    if "Conjuration" not in ((saved.get("custom_class") or {}).get("major_skills") or ("Conjuration",)):
        return False
    training, last = getattr(session, "training", None), getattr(session, "saved_stats", None) or {}
    left = training.points_left(last, "Conjuration") if training else None
    since, casts = getattr(session, "_summoned", (None, 0))
    return left is None or left <= CAST_POINTS * (1 + (casts if since == id(last) else 0))


def ready(session: Any) -> tuple[Partner, set[str]] | None:
    """The creature to train on and what for, when this level gains by it. Whatever the place is like."""
    want = wanted(session)
    if not want or _uses_up(session) or not (partner := choose(session, want)):
        return None
    return partner, want


def offer(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """The row for `preparation.do_now`, where it can be done at once."""
    why = unfit(session, obs)
    if why not in (None, *ELSEWHERE) or not (found := ready(session)) or (why and not _apart(session)):
        return None
    partner, want = found
    return {"id": "spar_partner", "action": {"type": "spar"}, "helps": ["level", "skills"], "seconds": 240,
            "summary": f"Train {' and '.join(sorted(want))} here on a {partner.creature} you summon yourself "
                       f"({partner.name}), one after the other, in one action. It needs no search for an "
                       "enemy, and there is nothing to loot"
                       + (". It first walks off to a place without people" if why else "")}


def how(session: Any) -> str:
    """The same, for the text of a goal. Empty when there is no such spell or nothing to gain."""
    if not (found := ready(session)):
        return ""
    partner, want = found
    return ("Use spar without a ref, outside of towns and with no enemy near: it walks away from people by "
            f"itself, summons a {partner.creature} and trains {' and '.join(sorted(want))} on it, one after "
            "the other. ")


def unfit(session: Any, obs: dict[str, Any], mine: str | None = None) -> str | None:
    """Why not here and now."""
    if obs.get("mode") != 1:
        return "menu_opened"
    if skills.swimming(obs):
        return "in_water"
    if skills._hostiles(obs, skills.HOSTILE_NEAR) - {mine}:
        return "hostile_near"
    if any(r["type"] == "NPC_" and not r["dead"] and r["dist"] <= ALONE for r in protocol.nearby_raw(obs)):
        return "people_near"
    cell, at = getattr(session, "_no_room", (None, None))
    if at and obs.get("pos") and cell == obs.get("cell_id") and math.dist(at, obs["pos"]) <= NO_ROOM:
        return "no_room"
    return None


HINTS = {
    "people_near": "Someone is near, and a guard would join in. Leave this place and spar again: in the open "
                   "country it finds a spot without people by itself.",
    "no_partner": "You know no spell that summons a creature fit to train on.",
    "nothing_to_train": "This level needs no more of what sparring trains.",
    "hostile_near": "An enemy came. Deal with it, then spar again.",
    "in_water": "Get out of the water first.",
    "level_over": "One more cast would raise Conjuration, a major skill, and end this level too early. Fill "
                  "the rest of its bonuses another way.",
    "no_show": "The spell brought nothing here. Go somewhere with more room.",
    "no_room": "Something lies between you and what you summon here. Walk off to open, level ground, then "
               "spar again.",
}


def _apart(session: Any) -> list[float] | None:
    """The nearest place on a path in the open country that is away from everyone she sees. In a town the
    next street has people too, and a guard."""
    obs, grid = session.cur, skills.nav_for(session, session.cur)
    if grid is None or grid is not getattr(session, "nav", None) or protocol.is_interior(obs):
        return None
    people = [r["pos"] for r in protocol.nearby_raw(obs) if r["type"] == "NPC_" and not r["dead"]]
    cell, at = getattr(session, "_no_room", (None, None))
    return navguide.nearest_where(
        grid, obs["pos"], lambda p: all(math.dist(p[:2], q[:2]) >= ALONE + MARGIN for q in people)
        and not (at and math.dist(at[:2], p[:2]) <= NO_ROOM), APART)


def _walk_apart(session: Any) -> tuple[str | None, dict[str, Any]]:
    """life_01_025 pressed forward five times to get away from a guard, and then forgot what for."""
    spent = {"steps": 0, "frames": 0}
    why = unfit(session, session.cur)
    for _ in range(WALKS):
        if why not in ELSEWHERE or (place := _apart(session)) is None:
            break
        walk = skills.travel(session, place)
        for key in spent:
            spent[key] += int(walk.get(key) or 0)
        why = unfit(session, session.cur)
        if walk["outcome"] != "arrived":
            break
    return why, spent


def train(session: Any) -> dict[str, Any]:
    """Summon it, train sword and shield on it, and again, until the level needs no more of either."""
    out: dict[str, Any] = {"outcome": "done", "steps": 0, "frames": 0, "summons": 0, "blows": 0, "blocked": 0,
                           "gains": {}, "hp_before": session.cur.get("hp")}
    seen: dict[str, int] = {}

    def step(turn: Any, phase: str) -> dict[str, Any]:
        after = session.step(turn, phase)
        out["steps"] += 1
        out["frames"] += int(after.get("frames_run") or 0)
        for skill in advancement.fresh_gains(after, seen):
            out["gains"][skill] = out["gains"].get(skill, 0) + 1
        return after

    def add(part: dict[str, Any]) -> None:
        for key in ("steps", "frames"):
            out[key] += int(part.get(key) or 0)

    if ready(session):
        _, walked = _walk_apart(session)
        add(walked)
    before, during, spell = chores.outfit(session), None, None
    outcome, missing, ref, notices = None, 0, None, 0
    while outcome is None:
        # life_01_025 was a Journeyman at Blocking now, and had to press Ok and ask for the training again.
        if notices < NOTICES and (gone := duel_notice.dismiss_promotion(session, True)):
            notices += 1
            add({"steps": gone[0], "frames": gone[1] + gone[2]})
            continue
        obs, want = session.cur, wanted(session)
        full = (obs.get("possessions") or {}).get("max_hp") or 0
        partner = choose(session, want)
        if why := unfit(session, obs, ref):
            outcome = why
        elif not want:
            outcome = "gained" if out["summons"] else "nothing_to_train"
        elif partner is None:
            outcome = "no_partner"
        elif _uses_up(session):
            outcome = "level_over"
        elif out["frames"] >= MOST_FRAMES:
            outcome = "done"
        elif missing >= NO_SHOW:
            outcome = "no_show"
        if outcome:
            break
        if ref and (still := skills._find(obs, ref)) and not still["dead"]:
            outcome = _bout(session, ref, partner, want, step, out)  # it keeps the one she has
            continue
        rank = (leveling.current(session).get("skills") or {}).get("Conjuration") or 0
        if (obs.get("hp") or 0) < HURT * full or (obs.get("mp") or 0) < price(partner, rank):
            with protocol.hurried(session):
                waited = care.wait_hour(session)
            add(waited)
            if waited["outcome"] not in ("restored", "partial", "mp_full"):
                outcome = waited["outcome"]
                break
            if (session.cur.get("hp") or 0) < HURT * full:
                healed = care.heal(session)
                add(healed)
                spell = None  # another one is chosen now
                if (session.cur.get("hp") or 0) < HURT * full:
                    outcome = "hurt"
                    break
            continue
        if spell != partner.spell:
            ok, steps, frames = combat_magic.select(session, partner.name)
            add({"steps": steps, "frames": frames})
            if not ok:
                outcome = "cast_failed"
                break
            spell = partner.spell
        skill = next(iter(want - {"Block"}), kit.weapon(session))
        if (arm := _arm(session, skill)) and arm not in chores.worn_names(session):
            run = chores.loot._Search(session)
            run.wear([arm], blunt=True)
            during = chores.worn_names(session)
        ref = _summon(session, partner, step)
        if ref is None:
            missing += 1
            continue
        missing, out["summons"] = 0, out["summons"] + 1
        outcome = _bout(session, ref, partner, want, step, out)
    if session.cur.get("mode") == 1 and during is not None:
        chores.redress(session, before, during)
    return {**out, "outcome": outcome, "hp_after": session.cur.get("hp"),
            **({"with": partner.creature} if out["summons"] and partner else {}),
            **({"hint": HINTS[outcome]} if outcome in HINTS else {})}


def _summon(session: Any, partner: Partner, step: Any) -> str | None:
    """Cast, and wait for it to stand there."""
    if (session.cur.get("body") or {}).get("weapon_out") != 1:
        step(protocol.compile_action({"type": "press", "key": "ready"}, session.seq), "partner_ready")
    for _ in range(chores.SETTLE_TICKS):
        if (session.cur.get("body") or {}).get("act") in (None, chores.IDLE):
            break
        step(protocol.TurnFile(session.seq, 10, False, shot=False), "partner_settle")
    there = {r["ref"] for r in protocol.nearby_raw(session.cur)}
    turn = protocol.compile_action({"type": "press", "key": "cast"}, session.seq)
    turn.frames = chores.CAST_SHOWN
    last = id(getattr(session, "saved_stats", None) or {})
    since, casts = getattr(session, "_summoned", (None, 0))
    session._summoned = last, 1 + (casts if since == last else 0)
    for _ in range(3):
        obs = step(turn, "partner_cast")
        for row in protocol.nearby_raw(obs):
            if row["type"] == "CREA" and row["ref"] not in there and not row["dead"] and (
                    row["hp_base"] == partner.health):
                return row["ref"]
        if obs.get("mode") != 1:
            return None
        turn = protocol.TurnFile(session.seq, 40, False, shot=False)
    return None


def _left(obs: dict[str, Any], partner: Partner) -> float:
    """Seconds until it is gone, by the effect on her."""
    for effect in (obs.get("possessions") or {}).get("effects") or ():
        if effect.get("active") and (
                protocol.fmt_id(protocol.parse_hex_id(effect.get("spell_id"))) == partner.spell):
            return float(effect.get("remaining_s") or 0.0)
    return 0.0


def _bout(session: Any, ref: str, partner: Partner, want: set[str], step: Any,
          out: dict[str, Any]) -> str | None:
    """One creature. It starts to fight back at the third blow. Then the shield, for as long as leaves time to
    kill it with the sword, which is the only part of it that trains the sword.

    onward_try_023 stood among fallen planks, with the Skeleton 270 units off. She walked against the wood for
    two minutes and summoned five of them. So she goes round to it once, and gives the place up after that."""
    dealt: list[float] = []
    held, idle, reach = False, 0, REACH
    still, walked, why = 0, False, "no_room"
    while idle < MISSES:
        obs = session.cur
        foe, hp = skills._find(obs, ref), obs.get("hp") or 0
        full = (obs.get("possessions") or {}).get("max_hp") or 0
        if (obs.get("mode") != 1 or foe is None or foe["dead"] or hp <= 0
                or skills._hostiles(obs, chores.COMPANY) - {ref}):
            why = None
            break
        if still >= STILL:
            if walked:
                break
            still, walked = 0, True
            way = skills.go_to(session, ref)
            out["steps"] += int(way.get("steps") or 0)
            out["frames"] += int(way.get("frames") or 0)
            if (session.cur.get("body") or {}).get("weapon_out") == 0:  # put away on arrival at a friend
                step(protocol.compile_action({"type": "press", "key": "ready"}, session.seq), "partner_ready")
            continue
        per = sum(dealt) / len(dealt) if dealt else foe["hp"]
        need_s = (foe["hp"] or 0) / max(per, 0.5) * 1.1 + 2.0 if want - {"Block"} else 0.0
        shield = "Block" in want and bool(foe["hostile"]) and _left(obs, partner) > need_s
        if hp < chores.TRAIN_HEALTH * full:
            shield = False  # end it
        turned, lines, n = chores.face(session, obs, foe)
        if shield:
            if not held:
                lines.append("0 mouse_button 1 down")
            held = True
            after = step(protocol.TurnFile(
                session.seq, max(chores.SPAR_TICK, n), False, sorted(lines, key=_frame), keep_buttons=2),
                "partner_block")
            if FELT < hp - (after.get("hp") or 0) <= THROUGH * full:
                out["blocked"] += 1
            continue
        if held:
            lines.append("0 mouse_button 1 up")
            held = False
        if foe["dist"] > reach:
            lines += ["0 key_down 0x11", "9 key_up 0x11"]
            frames, struck = max(12, n), False
        elif abs(turned) > 15.0:
            frames, struck = max(4, n), False
        else:
            lines += [f"{n} mouse_button 0 down", f"{n + 3} mouse_button 0 up"]
            frames, struck = n + STRIKE_FRAMES, True
        after = step(protocol.TurnFile(session.seq, frames, False, sorted(lines, key=_frame)),
                     "partner_strike")
        now = skills._find(after, ref)
        blow = (foe["hp"] or 0) - ((now or {}).get("hp") or 0)
        if not struck and now and foe["dist"] > reach:
            still = 0 if foe["dist"] - now["dist"] >= GAIN else still + 1
        if struck and blow > 0.05:
            dealt.append(blow)
            out["blows"] += 1
            idle = 0
        else:
            idle += 1
            if struck:
                reach = max(CLOSE, min(reach, foe["dist"]) - NEARER)
    if held and session.cur.get("mode") == 1:
        step(protocol.TurnFile(session.seq, 2, False, ["0 mouse_button 1 up"]), "partner_lower")
    if why:
        session._no_room = session.cur.get("cell_id"), list(session.cur.get("pos") or ()) or None
    return why


def _frame(line: str) -> int:
    return int(line.split()[0])
