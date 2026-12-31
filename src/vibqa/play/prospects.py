"""How a fight would end at what she deals and takes, measured in her own fights (AI-753).

The forecast took 14 health a second for everybody's blows. Over 2,350 s of duels in six sessions it was 5,
and she lost 2.3 a second to each foe on her. And some kinds heal by themselves, as the game's data has it: a
Dread Zombie 5 health a second, a troll up to 3. `rt_shara_60` took 1,031 health off one Dread Zombie in
200 s, and it healed 879 of them. Then it fought three at once, and died with none of the three below 70%.

Both numbers are hers and of now: a sword that is worn down and out of charge does half of what it did.
"""

from __future__ import annotations

import itertools
import math
from typing import Any

from vibqa.play import bestiary, combat_magic, companions, immunity, poisons
from vibqa.play import protocol as P
from vibqa.play.combat.memory import combat_memory

DEALT, LOST, PRIOR_S = 5.0, 2.3, 30.0  # health a second, and the seconds of fighting these count as
# What one costs her in a second against the usual one, by what the game's data gives it for a blow. Over
# 812 fights it was 1.73 and 0.097 for each point: a goblin (3) took 0.3 to 1.7, an ogre chief (40) 8.1.
# With one number for both, 140 health were foreseen where that ogre took 457 (batch1_neutral_083, AI-866).
AT_LEAST, BY_BLOW = 0.75, 0.042
MEMORY_S = 240.0  # what she did longer ago than this in fighting time says little about now
BLOW_S = 3.4  # from one blow that lands to the next: the middle of 608 fights of `batch1`
LONG_S = 150.0  # one that would take longer than this is not brought down
NEAR, FLOOR = 1500.0, 300.0  # who is in it: so far off, and so far up or down
# Of what her potions heal, the share that a fight leaves her time for, and how many bottles work at once in
# the game. In 2,388 of 2,565 fights she drank none, and 2 in the middle of the hard ones. Half of all that
# she carried hid every warning from who had brewed 60 (batch1_good_082, AI-866).
POTIONS, AT_ONCE = 0.5, 4
DEAR = 0.8  # a fight that costs more than this share of her health is worth a word: potions are for need
NO_CHOICE = "Running is no choice now"
CANNOT = "you cannot kill"
IN_THE_WAY = 170.0  # somebody nearer than this stands where she would have to walk
MAX_BAR_HEALTH = 360  # ceiling for loss-priced preparation health so a setback never deadlocks


def _pace(session: Any) -> list[float]:
    """[health dealt, in seconds, health lost, in seconds times foes], of late."""
    state = getattr(session, "_stash", None)
    memory = combat_memory(session)
    row = state.get("fight_pace") if isinstance(state, dict) else memory.fight_pace
    if not isinstance(row, list) or len(row) != 4:
        row = [DEALT * PRIOR_S, PRIOR_S, LOST * PRIOR_S, PRIOR_S]
        if isinstance(state, dict):
            state["fight_pace"] = row
        else:
            memory.fight_pace[:] = row
            return memory.fight_pace
    memory.fight_pace = row
    return row


def weight(base: Any) -> float:
    """How hard this kind hits against the usual one. People count as usual: they hit with what they carry. So
    does a creature whose blows do nothing, for all it does is magic."""
    blow = bestiary.kind(base).blow if base else 0.0
    return AT_LEAST + BY_BLOW * blow if blow > 0 else 1.0


def note(session: Any, dealt: float, lost: float, seconds: float, foes: float, base: Any = None) -> None:
    """The end of a fight in which she struck. `base`: whom she fought; any others count as the same kind."""
    if seconds <= 0:
        return
    row, keep = _pace(session), MEMORY_S / (MEMORY_S + seconds)
    for i, more in enumerate((dealt, seconds, lost, seconds * max(1.0, foes) * weight(base))):
        row[i] = round(row[i] * keep + more, 1)


def pace(session: Any) -> tuple[float, float]:
    """Health she takes off a foe in a second, and that a foe of the usual kind takes off her."""
    dealt, seconds, lost, by_foes = _pace(session)
    return dealt / seconds, lost / by_foes


def takes(session: Any, base: Any, hp: float, used: dict[str, int] | None = None) -> float | None:
    """Seconds until one of this kind falls, None when it heals about as fast as she hurts it.

    The bottles in her pack count, one with each blow that lands. batch1_knight_035 carried six of Turpentine,
    made for Painted Trolls, and read of the first one "you cannot kill it": so it ran past, and into all six
    of them (AI-805). `used` counts the bottles that others get first."""
    net = pace(session)[0] - poisons.heals(session, base)
    clock, used = 0.0, {} if used is None else used
    if vials := poisons.supply(session, getattr(session, "cur", None) or {}, base, hp):
        name, harm, count = vials
        blow = harm + net * BLOW_S  # what is gone from it when the next bottle is due
        if blow > 0:
            n = min(max(0, count - used.get(name, 0)), math.ceil(hp / blow))
            used[name] = used.get(name, 0) + n
            clock, hp = BLOW_S * min(n, hp / blow), max(0.0, hp - n * blow)
    clock += hp / net if net > 0 else math.inf if hp else 0.0
    return clock if clock <= LONG_S else None


def helped(session: Any, obs: dict[str, Any], foe: Any = None) -> bool:
    """Whether somebody fights beside her: one who goes with her, or anybody who is after this foe."""
    friends, foe = combat_memory(session).companions.known, P.parse_hex_id(foe)
    at = obs.get("pos")
    return bool(at) and any(
        not r.get("hostile") and not r.get("dead") and r.get("pos")
        and math.dist(r["pos"][:2], at[:2]) <= NEAR and abs(r["pos"][2] - at[2]) <= FLOOR and (
            P.parse_hex_id(r["ref"]) in friends or foe is not None and P.parse_hex_id(r.get("after")) == foe)
        for r in companions.people(obs))


def _each(session: Any, obs: dict[str, Any], foes: dict[str, dict[str, Any]]) -> dict[str, float | None]:
    """How long each of them takes, the weakest first at the bottles. Without those of whom that is not known:
    what she cannot kill alone may well fall to two. batch1_neutral_120 read "heals 20 health a second and you
    deal about 14: you cannot kill it" of the Gatekeeper with Jayred at its side, who had come to shoot it,
    and ran. They killed it on the next try (AI-916)."""
    used: dict[str, int] = {}
    each: dict[str, float | None] = {}
    for ref, r in sorted(foes.items(), key=lambda x: x[1]["hp"]):
        stood = _stood(session, obs, r["base"], float(r["hp"]), ref)
        seconds = None if stood else takes(session, r["base"], float(r["hp"]), used)
        if seconds is not None or stood or not helped(session, obs, ref):
            each[ref] = seconds
    return each


def _stood(session: Any, obs: dict[str, Any], base: Any, hp: float, ref: Any = None) -> bool:
    """Whether it healed as fast as she hurt it when she fought one like it with what she would fight it with
    now: the weapon in her hand, or for one that plain steel does not hurt the one that she draws for it.
    With bottles enough to kill it the last time does not count, nor with somebody beside her when she was
    alone then."""
    then = (getattr(session, "too_strong", None) or {}).get(base) or {}
    if not then.get("regenerates") or "weapon" not in then or cured(session, base):
        return False
    if not then.get("helped") and helped(session, obs, ref):
        return False
    if (vials := poisons.supply(session, obs, base, hp)) and vials[1] * vials[2] >= hp:
        return False
    best = next(iter(immunity.arms(session)), None) if immunity.proof(session, base) else None
    # Without a name it is a fight from before AI-803 that killed her: what it was is not known.
    return then["weapon"] in (None, best[1] if best else immunity.in_hand(obs))


def cured(session: Any, base: Any) -> bool:
    """Whether she can take its healing away or has done so: a fight that was lost to it says nothing now."""
    return bestiary.kind(base).regrows > 0 and poisons.heals(session, base) <= 0


def unbeaten(session: Any) -> dict[str, str]:
    """Base to name of the kinds that would heal as fast as she hurts them with what she has now, by the
    fights that she lost to them."""
    obs = getattr(session, "cur", None) or {}
    lost = getattr(session, "too_strong", None) or {}
    return {base: str(seen.get("name") or "") for base, seen in lost.items()
            if _stood(session, obs, base, math.inf)}


def outheals(session: Any) -> dict[str, tuple[str, float]]:
    """Base to name and healing of the kinds that heal at least as fast as she hurts anybody, by the game's
    data alone. vanilla_new_evil learned that of Gable the Traitor when he stood before her, and by then he
    was after her: she was dead twice, and went down to him once more."""
    dealt, obs = pace(session)[0], getattr(session, "cur", None) or {}
    return {base: (name, grows) for base, name in bestiary.healers(bestiary.level_of(session)).items()
            if (grows := poisons.heals(session, base)) >= dealt
            and not poisons.supply(session, obs, base, math.inf)}


def hopeless(session: Any) -> dict[str, str]:
    """Base to name of all kinds that she cannot bring down as she is, whether she has met them or not."""
    return {**{base: name for base, (name, _) in outheals(session).items()}, **unbeaten(session)}


def _foes(obs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    z = (obs.get("pos") or (0.0, 0.0, 0.0))[2]
    return {r["ref"]: r for r in P.nearby_raw(obs)
            if r["type"] in ("CREA", "NPC_") and r["hostile"] and not r["dead"] and (r.get("hp") or 0) > 0
            and r["dist"] <= NEAR and abs(r["pos"][2] - z) <= FLOOR}


def _price(session: Any, each: dict[str, float | None],
           foes: dict[str, dict[str, Any]]) -> tuple[float, float]:
    """Seconds until all have fallen that can, and the health it costs with the others about."""
    clock = cost = 0.0
    hits = {ref: weight(foes[ref]["base"]) for ref in each}
    for ref, seconds in sorted(((r, s) for r, s in each.items() if s is not None), key=lambda row: row[1]):
        clock += seconds
        cost += pace(session)[1] * seconds * sum(hits.values())
        del hits[ref]
    return clock, cost


def _healing(session: Any, obs: dict[str, Any]) -> float:
    bottles = (p["total"] for p in combat_magic.healing_potions(session, obs)
               for _ in range(min(p["count"], AT_ONCE)))
    return POTIONS * sum(itertools.islice(bottles, AT_ONCE))  # the strongest come first


def too_much(session: Any) -> bool:
    """Whether those around her would cost her more than she has, or one of them does not fall at all. Six
    times running had not helped, and was refused: "fight" (AI-317). One of these fights could be won by this
    count, and she won it. Of the five others four were her death within a few moves (AI-784)."""
    obs = getattr(session, "cur", None) or {}
    foes, hp = _foes(obs), obs.get("hp")
    if not foes or not isinstance(hp, (int, float)):
        return False
    each = _each(session, obs, foes)
    return None in each.values() or _price(session, each, foes)[1] > hp + _healing(session, obs)


def hemmed(session: Any) -> list[dict[str, Any]]:
    """Who stands in her way, the one that falls first at the front, when she cannot get a step away.

    batch1_neutral_030 was told that five enemies would cost 616 health, and that it had 69. So it went on
    trying to run, 60 times, with its back in a corner. Two of the five were rats with 4 health (AI-790)."""
    obs, progress = getattr(session, "cur", None) or {}, getattr(session, "progress", None)
    if not getattr(progress, "pinned", None) or not progress.hemmed(obs.get("pos")):
        return []
    return sorted((r for r in _foes(obs).values() if r["dist"] <= IN_THE_WAY
                   and takes(session, r["base"], float(r["hp"])) is not None
                   and not _stood(session, obs, r["base"], float(r["hp"]), r["ref"])
                   and not immunity.hopeless(session, r["base"])),
                  key=lambda r: r["hp"])


def _hemmed_in(session: Any, rows: list[dict[str, Any]]) -> str:
    first = rows[0]
    name = session.name_of(first["ref"], first["base"]) if hasattr(session, "name_of") else None
    many = "one enemy stands" if len(rows) == 1 else f"{len(rows)} enemies stand"
    return (f"{len(session.progress.pinned)} tries to get away from here have not moved you a step, and "
            f"{many} in the way. {NO_CHOICE}, whatever the fight may cost. Strike down what stands in the "
            f"way, the weakest first: {name or 'the nearest'} {first['ref']} has {first['hp']:.0f} health")


def annotate(session: Any, visible: dict[str, Any]) -> None:
    """Says of an enemy that it cannot be brought down, and of all together when they would cost too much."""
    obs = getattr(session, "cur", None) or {}
    hp, foes = obs.get("hp"), _foes(obs)
    if not foes or not isinstance(hp, (int, float)):
        return
    dealt = pace(session)[0]
    stood = {ref for ref, r in foes.items() if _stood(session, obs, r["base"], float(r["hp"]), ref)}
    each = _each(session, obs, foes)
    for row in visible.get("nearby") or ():
        if row.get("ref") in each and each[row["ref"]] is None:
            grows = poisons.heals(session, foes[row["ref"]]["base"])
            if row["ref"] in stood or grows:
                row["killable"] = False
            row["outlook"] = (
                f"healed as fast as you hurt it when you fought it with this weapon: {CANNOT} it with "
                "what is in your hand. Go past it or leave"
                if row["ref"] in stood else
                f"heals {round(grows, 1):g} health a second and you deal about {dealt:.0f}: {CANNOT} "
                "it with what is in your hand. Go past it or leave"
                if grows else
                f"takes minutes to kill at the {dealt:.0f} health a second you deal")
        elif row.get("ref") in foes and row["ref"] not in each:
            row["with_help"] = "too strong for you alone: fight it together with who is on your side"
    clock, cost = _price(session, each, foes)
    stays, healing = sum(s is None for s in each.values()), _healing(session, obs)
    if stays and len(each) > 1:
        visible["fight_outlook"] = (f"{stays} of the {len(each)} enemies here cannot be killed with what is "
                                    "in your hand. Do not stay for this fight: go on past them, or leave")
    elif cost > DEAR * hp:
        visible["fight_outlook"] = (
            f"To kill {f'all {len(each)}' if len(each) > 1 else 'it'} would take about {clock:.0f} s and "
            f"cost you about {cost:.0f} health. You have {hp:.0f}"
            + (f", and time in it for potions that heal about {healing:.0f}" if healing else ""))
    if rows := hemmed(session):
        visible.pop("fight_outlook", None)
        visible["hemmed_in"] = _hemmed_in(session, rows)


def area_clear_of_hostiles(obs: dict[str, Any]) -> bool:
    """Whether no live hostile stands within fighting reach on this floor."""
    return not _foes(obs)


def loss_bar_health(session: Any, losses: Any) -> int:
    """Health needed to finish at least one foe and survive the encounter that barred a story part (AI-1083).

    Returns 0 when no loss records named enemies or bestiary data is unloaded. Upgrading her weapon DPS or
    carrying stronger healing potions lowers the remaining health bar automatically."""
    if not isinstance(losses, (list, tuple)) or not bestiary.BOOK.actors:
        return 0
    by_name: dict[str, list[tuple[int, float]]] = {}
    for fid, row in bestiary.BOOK.actors.items():
        if row[0]:
            by_name.setdefault(row[0].casefold(), []).append((fid, float(row[2])))
    if not by_name:
        return 0
    obs = getattr(session, "cur", None) or {}
    healing = _healing(session, obs)
    _, lost_rate = pace(session)
    best_need = 0
    for row in reversed(losses):
        foes_map = row.get("foes") if isinstance(row, dict) else None
        if not isinstance(foes_map, dict) or not foes_map:
            continue
        lvl = bestiary.level_of(session) or (row.get("level") if isinstance(row.get("level"), int) else 8)
        resolved: list[tuple[int, float, float, int]] = []
        for name, count in foes_map.items():
            n = int(count) if isinstance(count, (int, float)) and count > 0 else 0
            hits = by_name.get(str(name).casefold())
            if not n or not hits:
                continue
            fid, blow = max(hits, key=lambda pair: weight(pair[0]))
            est_hp = max(50.0, (12.0 + 3.0 * max(blow, 8.0)) * max(1.0, lvl / 6.0))
            resolved.append((fid, weight(fid), est_hp, n))
        if not resolved:
            continue
        # Price killing one lead foe while surviving one companion's blows before retreating through a door.
        fid, w_main, est_hp, n_main = max(resolved, key=lambda item: item[1])
        seconds = takes(session, P.fmt_id(fid), est_hp)
        dur = min(LONG_S * 0.5, seconds if seconds is not None else LONG_S * 0.5)
        extra_w = w_main if n_main > 1 else max((r[1] for r in resolved if r[0] != fid), default=0.0)
        cost = lost_rate * dur * (w_main + 0.5 * extra_w)
        best_need = max(best_need, min(MAX_BAR_HEALTH, math.ceil(max(0.0, cost - healing))))
        break
    return best_need
