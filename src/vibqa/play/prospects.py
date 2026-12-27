"""How a fight would end at what she deals and takes, measured in her own fights (AI-753).

The forecast took 14 health a second for everybody's blows. Over 2,350 s of duels in six sessions it was 5,
and she lost 2.3 a second to each foe on her. And some kinds heal by themselves, as the game's data has it: a
Dread Zombie 5 health a second, a troll up to 3. `rt_shara_60` took 1,031 health off one Dread Zombie in
200 s, and it healed 879 of them. Then it fought three at once, and died with none of the three below 70%.

Both numbers are hers and of now: a sword that is worn down and out of charge does half of what it did.
"""

from __future__ import annotations

from typing import Any

from vibqa.play import bestiary, combat_magic, immunity
from vibqa.play import protocol as P

DEALT, LOST, PRIOR_S = 5.0, 2.3, 30.0  # health a second, and the seconds of fighting these count as
MEMORY_S = 240.0  # what she did longer ago than this in fighting time says little about now
LONG_S = 150.0  # one that would take longer than this is not brought down
NEAR, FLOOR = 1500.0, 300.0  # who is in it: so far off, and so far up or down
POTIONS = 0.5  # of what her potions heal, the share that a fight leaves her time for
DEAR = 0.8  # a fight that costs more than this share of what she has is worth a word


def _pace(session: Any) -> list[float]:
    """[health dealt, in seconds, health lost, in seconds times foes], of late."""
    state = getattr(session, "_stash", None)
    home = state if isinstance(state, dict) else session.__dict__
    row = home.get("fight_pace")
    if not isinstance(row, list) or len(row) != 4:
        row = home["fight_pace"] = [DEALT * PRIOR_S, PRIOR_S, LOST * PRIOR_S, PRIOR_S]
    return row


def note(session: Any, dealt: float, lost: float, seconds: float, foes: float) -> None:
    """The end of a fight in which she struck."""
    if seconds <= 0:
        return
    row, keep = _pace(session), MEMORY_S / (MEMORY_S + seconds)
    for i, more in enumerate((dealt, seconds, lost, seconds * max(1.0, foes))):
        row[i] = round(row[i] * keep + more, 1)


def pace(session: Any) -> tuple[float, float]:
    """Health she takes off a foe in a second, and that each foe takes off her."""
    dealt, seconds, lost, by_foes = _pace(session)
    return dealt / seconds, lost / by_foes


def takes(session: Any, base: Any, hp: float) -> float | None:
    """Seconds until one of this kind falls, None when it heals about as fast as she hurts it."""
    net = pace(session)[0] - bestiary.kind(base, bestiary.level_of(session)).regrows
    return hp / net if net > 0 and hp / net <= LONG_S else None


def _stood(session: Any, obs: dict[str, Any], base: Any) -> bool:
    """Whether she has fought one like it with what is in her hand, and it healed as fast as she hurt it."""
    then = (getattr(session, "too_strong", None) or {}).get(base) or {}
    return bool(then.get("regenerates")) and "weapon" in then and then["weapon"] == immunity.in_hand(obs)


def _foes(obs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    z = (obs.get("pos") or (0.0, 0.0, 0.0))[2]
    return {r["ref"]: r for r in P.nearby_raw(obs)
            if r["type"] in ("CREA", "NPC_") and r["hostile"] and not r["dead"] and (r.get("hp") or 0) > 0
            and r["dist"] <= NEAR and abs(r["pos"][2] - z) <= FLOOR}


def _price(session: Any, each: dict[str, float | None]) -> tuple[float, float]:
    """Seconds until all have fallen that can, and the health it costs with the others about."""
    clock = cost = 0.0
    for left, seconds in enumerate(sorted(s for s in each.values() if s is not None)):
        clock += seconds
        cost += pace(session)[1] * seconds * (len(each) - left)
    return clock, cost


def _healing(session: Any, obs: dict[str, Any]) -> float:
    return POTIONS * sum(p["total"] * p["count"] for p in combat_magic.healing_potions(session, obs))


def too_much(session: Any) -> bool:
    """Whether those around her would cost her more than she has, or one of them does not fall at all. Six
    times running had not helped, and was refused: "fight" (AI-317). One of these fights could be won by this
    count, and she won it. Of the five others four were her death within a few moves (AI-784)."""
    obs = getattr(session, "cur", None) or {}
    foes, hp = _foes(obs), obs.get("hp")
    if not foes or not isinstance(hp, (int, float)):
        return False
    each = {ref: None if _stood(session, obs, r["base"]) else takes(session, r["base"], float(r["hp"]))
            for ref, r in foes.items()}
    return None in each.values() or _price(session, each)[1] > hp + _healing(session, obs)


def annotate(session: Any, visible: dict[str, Any]) -> None:
    """Says of an enemy that it cannot be brought down, and of all together when they would cost too much."""
    obs = getattr(session, "cur", None) or {}
    hp, foes = obs.get("hp"), _foes(obs)
    if not foes or not isinstance(hp, (int, float)):
        return
    dealt = pace(session)[0]
    stood = {ref for ref, r in foes.items() if _stood(session, obs, r["base"])}
    each = {ref: None if ref in stood else takes(session, r["base"], float(r["hp"]))
            for ref, r in foes.items()}
    for row in visible.get("nearby") or ():
        if row.get("ref") in each and each[row["ref"]] is None:
            grows = bestiary.kind(foes[row["ref"]]["base"], bestiary.level_of(session)).regrows
            row["outlook"] = (
                "healed as fast as you hurt it when you fought it with this weapon: you cannot kill it with "
                "what is in your hand. Go past it or leave"
                if row["ref"] in stood else
                f"heals {grows:g} health a second and you deal about {dealt:.0f}: you cannot kill it with "
                "what is in your hand. Go past it or leave"
                if grows else
                f"takes minutes to kill at the {dealt:.0f} health a second you deal")
    clock, cost = _price(session, each)
    stays, healing = sum(s is None for s in each.values()), _healing(session, obs)
    if stays and len(each) > 1:
        visible["fight_outlook"] = (f"{stays} of the {len(each)} enemies here cannot be killed with what is "
                                    "in your hand. Do not stay for this fight: go on past them, or leave")
    elif cost > DEAR * (hp + healing):
        visible["fight_outlook"] = (
            f"To kill {f'all {len(each)}' if len(each) > 1 else 'it'} would take about {clock:.0f} s and "
            f"cost you about {cost:.0f} health. You have {hp:.0f}"
            + (f", and potions for {healing:.0f} more" if healing else ""))
