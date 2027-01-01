"""Somebody who goes with her (AI-511).

shara_after_068 let Dar-Ma out of her cell in Hackdirt. Dar-Ma followed her through a trapdoor into the inn,
two of the Brethren behind them, with 95 and 88 health against her 277. An enemy after somebody else did not
count as hers, so she went on to the street door and out. A follower in a fight does not come along: Dar-Ma
was 900 units behind, at 44 percent, and died.

The game keeps a list of who follows the player, and the shim tells it (`follows`). Whoever is after one of
them counts as her enemy, her walk stops once to say so, and no door is taken by itself while they fight.

Whoever she goes with counts too. In the field before Bruma the plan of batch1_good_111 was to stay beside
Martin, who follows nobody. Up to five Daedra were on him and one or none on her, and all but that one were
left to him: she fought at the edge of it until "Martin has been slain. All hope is now lost." (AI-913)
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import bestiary, welcome
from vibqa.play import protocol as P
from vibqa.play.combat.memory import combat_memory

ATTACKED = "companion_attacked"
KEPT = 1800  # frames a follower who fights still counts: the game may take them off its list for that long
CONJURED = 0xFF000000  # references made in play. A summoned creature is one, and no loss
LAG = 1800  # frames: somebody seen this lately is still on the way. Erthor took 25 seconds for one door
LOW = 50  # percent of their health at which she is told once more
BLADE_CONE = 30.0  # degrees. A blow lands within 20 (fCombatHitConeAngle), and both of them move meanwhile
BESIDE_CONE = 12.0  # while the foe stands: she looks at it, and both of them move meanwhile
BARE_CONE = 5.0  # the least that keeps a blow off a friend
BLADE_REACH = 250.0  # units a forward power attack may carry the blade
DEADLY = 100.0  # health that a heavy blow can take
BESIDE = 40.0  # units farther than the foe that somebody may stand and still be hit in its place
FALLS = 0.25  # share of its health below which the foe may be dead before the blow lands
STAYS = ("In a fight they do not come along. If you go on or take a door now, they stay behind and can die. "
         "Attack what attacks them.")
COMES = "They follow you, also through doors."
RISES = "Killed, it stands up again by itself within seconds. You need not defend it, nor stay for it."
GOES_WITH = "You go with them. Attack what attacks them: their death can end the quest, or the game."


def _ref(row: dict[str, Any]) -> int | None:
    return P.parse_hex_id(row.get("ref"))


def people(obs: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for r in obs.get("nearby") or ()
            if r.get("ft") in (35, 36) and _ref(r) not in (None, P.PLAYER_REF)]


def followers(obs: dict[str, Any]) -> set[str]:
    """Whom the game has on its list of those who follow the player, right now."""
    return {P.fmt_id(_ref(r)) for r in people(obs) if r.get("follows")}


def go_with(session: Any, ref: str) -> None:
    """She has set out to follow this one. It holds as long as they are not apart for longer than KEPT."""
    now = (getattr(session, "cur", None) or {}).get("world_frame")
    combat_memory(session).companions.lead = P.parse_hex_id(ref), now


def _her_lead(session: Any) -> int | None:
    return (combat_memory(session).companions.lead or (None,))[0]


def observe(session: Any, obs: dict[str, Any]) -> set[int]:
    """Whom she has to defend now: who goes with her, or she with them. Called on every game step."""
    registry = combat_memory(session).companions
    known = registry.known
    now, here = obs.get("world_frame"), set()
    lead, seen = registry.lead or (None, None)
    for row in people(obs):
        ref = _ref(row)
        if row.get("dead") or row.get("hostile") == 1 or ref >= CONJURED:
            known.pop(ref, None)
            if ref == lead:
                registry.lead = None
        elif row.get("follows"):
            known[ref] = now
            if ref == lead:  # now they go with her
                registry.lead = None
        elif ref == lead and isinstance(now, int) and isinstance(seen, int) and 0 <= now - seen <= KEPT:
            known[ref] = now
            registry.lead = lead, now
        elif ref in known and not ("after" in row and isinstance(now, int) and isinstance(known[ref], int)
                                   and 0 <= now - known[ref] <= KEPT):
            known.pop(ref)
        if ref in known:
            kind = bestiary.kind(row.get("base"))
            if kind.rises and not kind.person:  # Eldamil does so once, for a quest, and is mortal after that
                registry.rise.add(ref)
            else:
                here.add(ref)
    welcome.observe(session, obs)
    _notice_turned(session, obs, here)
    return here


def _notice_turned(session: Any, obs: dict[str, Any], with_her: set[int]) -> None:
    """Remember who was no enemy and became one through a blow of hers meant for somebody else (AI-614).

    That other one must have stood before her at the last look. Long after she had beaten Sir Gregory, Sir
    Casimir challenged batch1_good_143 and hurt themself on her shield. She took them for a friend and only
    ran away (AI-951).

    So does whoever told her to leave their home, and attacks because she is still there."""
    registry = combat_memory(session).companions
    before, now = registry.friends_hp, {}
    outlaws = getattr(session, "outlaws", None) or ()
    aim = P.parse_hex_id(registry.strikes_at)
    for row in people(obs):
        ref, hp = _ref(row), row.get("hp")
        if row.get("ft") != 35 or row.get("dead") or ref >= CONJURED or not isinstance(hp, (int, float)):
            continue
        if row.get("hostile") != 1:
            now[ref] = hp
        elif ref in before and P.fmt_id(P.parse_hex_id(row.get("base"))) not in outlaws and (
                registry.foe_stood and ref != aim and hp < before[ref] or _overstayed(session)):
            registry.turned.add(ref)
    registry.friends_hp = now
    registry.foe_stood = aim is not None and any(
        _ref(r) == aim and r.get("hostile") == 1 and not r.get("dead") for r in people(obs))


def _overstayed(session: Any) -> bool:
    from vibqa.play import alignment

    return welcome.told(session) and alignment.of(session).moral != "evil"


def turned(session: Any, obs: dict[str, Any]) -> list[tuple[str, float]]:
    """No enemies, but they fight her: she hit them, or stayed in their home. Nearest first, and how far."""
    known = combat_memory(session).companions.turned
    return sorted(((P.fmt_id(_ref(r)), math.dist(obs["pos"][:3], r["pos"][:3])) for r in people(obs)
                   if _ref(r) in known and r.get("hostile") == 1 and not r.get("dead") and r.get("pos")),
                  key=lambda x: x[1]) if known and obs.get("pos") else []


def at_peace(session: Any, ref: str) -> None:
    combat_memory(session).companions.turned.discard(P.parse_hex_id(ref))


def in_the_way(session: Any, obs: dict[str, Any], foe: str, *, tired: bool = False,
               heavy: bool = False) -> int:
    """Where to step so that a blow at this foe does not hit a friend: 1 right, -1 left, 0 it is clear.

    A blow hits one only: of those in reach whoever is nearest to where she looks (GetFacingTarget). While the
    foe lives, somebody a little to the side is in no danger. Farwil stood behind the Dremora with 6 health.
    It died first, and her power attack went on into Farwil. `tired`: she has tried for a while. `heavy`: a
    blow that takes a second to come down and carries her forward. The foe may be gone by then: Viera Lerus,
    with 7 health, died of one behind a Dremora that stepped aside. For whom it would kill that counts."""
    rows, at, aim = people(obs), obs.get("pos"), P.parse_hex_id(foe)
    it = next((r for r in rows if _ref(r) == aim and r.get("pos")), None)
    if it is None or not at:
        return 0
    outlaws, full = getattr(session, "outlaws", None) or (), it.get("hp_base")
    falls = isinstance(it.get("hp"), (int, float)) and bool(full) and it["hp"] <= FALLS * full
    far, ahead = math.dist(at[:2], it["pos"][:2]), _toward(at, it["pos"])
    cone = (BESIDE_CONE if tired else BLADE_CONE) if falls else BARE_CONE if tired else BESIDE_CONE
    for row in rows:
        if row.get("ft") != 35 or row.get("dead") or row.get("hostile") == 1 or _ref(row) == aim or (
                _ref(row) >= CONJURED or not row.get("pos")) or P.fmt_id(
                P.parse_hex_id(row.get("base"))) in outlaws:
            continue
        dist, side = math.dist(at[:2], row["pos"][:2]), P.wrap180(_toward(at, row["pos"]) - ahead)
        frail = heavy and (row.get("hp") or 0.0) <= DEADLY
        if abs(side) <= (BLADE_CONE if frail else cone) and dist <= BLADE_REACH and (
                falls or frail or dist <= far + BESIDE):
            # A step to the right moves what is near farther to the left than what is far.
            return (1 if side >= 0 else -1) * (1 if dist >= far else -1)
    return 0


def _toward(at: Any, to: Any) -> float:
    return math.degrees(math.atan2(to[0] - at[0], to[1] - at[1]))


def late(session: Any) -> list[int]:
    """Those who went with her a moment ago and are not here yet."""
    obs = session.cur
    now, here = obs.get("world_frame"), {_ref(r) for r in people(obs)}
    registry = combat_memory(session).companions
    return [ref for ref, seen in registry.known.items()
            if ref not in here and ref not in registry.rise and ref != _her_lead(session)
            and isinstance(now, int) and isinstance(seen, int) and 0 <= now - seen <= LAG]


def wait_for(session: Any, step: Any) -> bool:
    """Let them catch up before she speaks to somebody. rt_shara_06 brought Erthor home and asked for her
    reward while he was still behind the door: "I'll need to speak with Erthor before I write it" (AI-548)."""
    waited = False
    while late(session) and session.cur.get("mode") == 1 and not any(
            r.get("hostile") == 1 and not r.get("dead") for r in people(session.cur)):
        before = session.cur.get("world_frame")
        step()
        waited = True
        if session.cur.get("world_frame") == before:
            break
    return waited


def _to_defend(session: Any) -> set[int]:
    """Those who go with her and can be lost. An Everscamp that is killed stands up again after ten seconds.
    Every enemy goes for the four of them, and for that Veyrala broke off one walk after the other, then set
    out for a plant 72,000 units away and died on the road (AI-1194)."""
    registry = combat_memory(session).companions
    return registry.known.keys() - registry.rise


def attackers(session: Any, obs: dict[str, Any]) -> dict[int, list[str]]:
    """For each one of hers to defend, those that are after them. The game need not call them her enemies yet:
    two of the four behind Dar-Ma were not."""
    with_her = _to_defend(session)
    out: dict[int, list[str]] = {}
    for row in people(obs) if with_her else ():
        whom = P.parse_hex_id(row.get("after"))
        if whom in with_her and not row.get("dead") and _ref(row) not in with_her:
            out.setdefault(whom, []).append(P.fmt_id(_ref(row)))
    return out


def an_enemy(session: Any, row: dict[str, Any], with_her: set[int]) -> bool:
    """Whether this one is after somebody who goes with her, and to fight it is no crime: a creature, or a
    person outside the law. The game calls it no enemy of hers as long as it leaves her alone. Mogens and
    another of his gang killed Mazoga beside Shara, who saw only the two who were after herself (AI-717)."""
    return (row.get("hostile") == 0 and not row.get("dead") and _ref(row) not in with_her
            and P.parse_hex_id(row.get("after")) in with_her
            and (row.get("ft") == 36 or P.fmt_id(P.parse_hex_id(row.get("base"))) in (
                getattr(session, "outlaws", None) or ())))


def fighting(session: Any, obs: dict[str, Any]) -> bool:
    """Whether somebody would stay behind if she took a door now. Not the one she goes with: they were never
    to come along, and the way on may be that door, as before Bruma."""
    lead = _her_lead(session)
    with_her = _to_defend(session) - {lead}
    return bool(with_her) and (not with_her.isdisjoint(attackers(session, obs)) or any(
        _ref(row) in with_her and "after" in row and not row.get("dead") for row in people(obs)))


def _percent(row: dict[str, Any]) -> int | None:
    hp, full = row.get("hp"), row.get("hp_base")
    return round(100 * max(0.0, hp) / full) if hp is not None and full else None


def heed(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """Asked at each step of a walk: is one of them attacked? Told once for each enemy, and at half health.
    Not for an enemy she has no way to: three Dremora on the floor above shot at Burd, each of them ended her
    walk out of the tower, and the attack on them was refused."""
    from vibqa.play import reach  # it asks this module

    news = []
    told = combat_memory(session).companions.told
    rows = {_ref(r): r for r in people(obs)}
    for ref, foes in attackers(session, obs).items():
        if not (foes := [foe for foe in foes if reach.refusal(obs, foe) is None]):
            continue
        share = _percent(rows.get(ref) or {})
        facts = {(ref, foe) for foe in foes}
        if share is not None and share < LOW:
            facts.add((ref, "low"))
        if facts - told:
            told |= facts
            news.append({**_brief(session, obs, rows[ref]), "attacked_by": foes} if ref in rows else {
                "ref": P.fmt_id(ref), "attacked_by": foes})
    lead = P.fmt_id(_her_lead(session))
    return {"outcome": ATTACKED, "who": news, "hint": GOES_WITH if all(
            n["ref"] == lead for n in news) else STAYS} if news else None


def _brief(session: Any, obs: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    name = session.name_of(P.fmt_id(_ref(row)), P.fmt_id(P.parse_hex_id(row.get("base"))))
    out = {"ref": P.fmt_id(_ref(row)), "name": name, "health_pct": _percent(row)}
    if obs.get("pos") and row.get("pos"):
        out["dist"] = round(math.dist(obs["pos"][:3], row["pos"][:3]))
    return {k: v for k, v in out.items() if v is not None}


def view(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """What she is told about them at every decision."""
    with_her = combat_memory(session).companions.known
    rows = [r for r in people(obs) if _ref(r) in with_her and not r.get("dead")] if with_her else []
    if not rows:
        return None
    foes, rise = attackers(session, obs), combat_memory(session).companions.rise
    return {"who": [{**_brief(session, obs, r), **({"attacked_by": foes[_ref(r)]} if _ref(r) in foes else {}),
                     **({"rises": RISES} if _ref(r) in rise else {})} for r in rows],
            "note": STAYS if fighting(session, obs) else GOES_WITH if all(
                _ref(r) == _her_lead(session) for r in rows) else COMES}
