"""Enemies that are no part of a fight: after someone else, or with no way between them and us (AI-364).

The user, on `shara_kv_01`: "it's now concerned with an enemy that it cannot reach and cannot reach it". A
Scamp on a ledge 700 to 900 units up threw a fireball now and then. She attacked it five times without a blow,
was sent back to it by the attacker list, and the run stalled at full health.

The game knows both facts. `after` is the target of the enemy's combat controller, `can_reach` its own path
test (CombatController::CanReachTarget: a straight way, a drop it dares, or a path). They need a shim from
2026-12-23. With an older one nothing here applies.

The game renews `can_reach` only now and then: rt_door_b1 was bitten by a Clannfear that "could not reach" her
all the while. So an enemy that comes closer by its own steps has a way, whatever the flag says, and so has
one that stood beside us a moment ago. So has one to whom our own map of paths leads without a long way round:
of 27 such 17 were beside her within 20 seconds (AI-473). A goblin shaman was given up as out of reach, with
its zombie at her throat, and then every step she took away from it was stopped because it came after her.

The other way round, too: a way may be so long that nobody takes it. shara_kv_set2 held her shield up for
45 seconds towards an enemy 611 units above, out of sight, with `can_reach` at yes. The user: "the enemy is
hostile, sees us, wants to kill us but can't reach us, and we end up aiming at the enemy from a distance". So
what counts is whether the two are getting together. With a STOREY between them and neither nearer nor hurt
for STAND_OFF, it is let go. Our own wounds do not count: being shot at is no reason to stand there. Of 1,979
recorded fights this ends 164. 137 of them were not won, and in the other 27 the enemy came down later, which
makes it count again.

Such an enemy is marked `away` and its `hostile` is cleared, so travel, fights and choices all pass it by.
`hostile_game` keeps what the game said. It counts again as soon as it has a way to us or comes close.

A deer is on the game's list of enemies for a moment and then runs (onward_try_003: it ended two walks). It
never runs a combat package. All 933 enemies of 147 recorded sessions ran one from the first look, and the 15
that never did were deer. Such an animal is `calm` and no enemy, however near.

Whom it is after matters too. An enemy that fights another enemy is left to it. One that fights somebody who
is no enemy of hers does not stop her walk either, but she may help. In all nine refused attacks on record the
enemy was after a person on her side: Ilend Vonius at the Oblivion Gate, a legionary on the road, and Baurus
in the sewer (AI-379). Raven Camoran had 2 of 75 health left when the attack was refused, and Baurus died.

A shut gate keeps two apart who see each other through its bars. rt_life_26 stood at one in Miscarcand and
swung at two goblins behind it for a minute and a half, three times, and every walk away from them was ended
because they were so near (AI-662). A blow that does land shows that the gate is open after all.

With such a gate between them there is no need to wait and see. A Skeleton in a secret room of Miscarcand
ended every walk of rt_life_29 past its door: it saw her for a moment, forgot her, and the two seconds that
settle whether it has a way began again each time (AI-674).

An enemy without a way is a matter of its own while it is near: it may yet hop over. Not when the ground ends
between the two. A Dremora in `fall_lab_7` was knocked off a platform and hung in a gap 120 units below the
edge, 1,060 above the ground. She went for it 78 times, was held back at the edge every time, and stood there
for 36 seconds without a blow, while others came for her (AI-789).

An enemy that paces its room comes nearer with every second turn. A Dread Zombie behind the walls of Morimath
counted as on its way each time and ended the walks of batch1_neutral_097 for 14 decisions. So what tells is
whether it gets nearer than it has been: of 463 such in 157 sessions 191 were beside her within 20 seconds, of
398 that walked where they had walked before 40 (AI-877).

The flag of the game flickers. A Vampire Sorcerer behind a gate in Fanacas had a way 46 times within a quarter
of an hour by it, for up to 25 seconds, and came to her not once. Each time ended the walk past that gate, and
the blow after it found no way. So once it is settled that there is none, the flag alone is not believed for
KEPT. An enemy that really comes breaks new ground, or our map shows its way. In ten sessions the flag came
back to 11 such enemies. Four of them came, and were noticed 194 to 1,007 units before they were beside her.

A Gloom Wraith in Vahtacen Lorsel waits in a niche behind the wall, 150 units from the way. Our map shows a
path to it, and that near it mattered whatever the game said. It ended nine walks of batch1_good_233 and as
many of vanilla_new_good_069. In 32 sessions no enemy that had stood for ten seconds like that, out of sight
and without a way, took a blow in the next half minute, 34 times.
"""

from __future__ import annotations

import math
import os
from typing import Any

from vibqa.play import companions, footing, levers
from vibqa.play import protocol as P
from vibqa.play.combat.memory import combat_memory

NO_WAY, OTHER, STANDS_OFF = "no_way", "after_someone_else", "stands_off"
BEHIND = "behind_a_gate"
FRIEND = "after_a_friend"  # the only one of them she may attack
SETTLE = 120  # frames without a way: a controller starts with False before its first test
ROOTED = 600  # frames on one spot, unseen and without a way: it waits behind something
KEPT = 3600  # frames for which we remember that there was none, when it loses sight of us
COMING = 150.0  # units nearer to us within SETTLE by its own steps: it is on its way
LATELY, SETS_OUT = 30, 50.0  # or this much nearer in the last half second: it has just set out
LEVEL, PROVEN = 100.0, 600  # near us and this level with us: it had a way, and we believe it for 10 s
CLOSE = 300.0  # units in 3D: this near it matters whatever its path test says
# Frames of neither getting nearer nor hurting it. At 360 it cut twice as many later wins. VIBQA_STAND_OFF=0
# switches it off.
STAND_OFF = 480 if os.environ.get("VIBQA_STAND_OFF", "1") != "0" else math.inf
NEARER = 40.0  # units nearer than ever before: the two are getting together, or it breaks new ground
DETOUR = 2.0  # times the straight distance: a longer way on our map is no way for a fight
ABOUT = 1500.0  # units: whoever is this near is there still when she comes back in a moment
MOVED = 150.0  # while neither has gone farther than this, the floor is not looked at again
IN_THE_DOOR = 120.0  # units from the way: a shut door this near stands in it
STOREY = 250.0  # units up or down between us and an enemy that seldom comes (see `apart`)
OVERHEAD = 200.0  # nearly straight above or below her: no blade reaches so far
HELD_BACK = 60  # steps for which a stop at an edge says that the ground ends on the way to it


def _nearer(then: Any, now: Any, us: Any) -> float:
    """How much nearer to where we stand now an enemy came between two of its places."""
    return math.dist(then[:3], us[:3]) - math.dist(now[:3], us[:3]) if then and now and us else 0.0


def _new_ground(been: list[tuple[int, Any]], until: int, spot: Any, us: Any) -> bool:
    """Whether it is nearer to us now than it would have been at any place where it was up to that frame."""
    old = [math.dist(at[:3], us[:3]) for frame, at in been if frame <= until and at] if spot and us else []
    return bool(old) and min(old) - math.dist(spot[:3], us[:3]) >= NEARER


def apart(obs: dict[str, Any], actor: dict[str, Any]) -> bool:
    """Whether height keeps this enemy and us from each other. Of 380 over a STOREY up or down in all Kvatch
    runs 24 were beside her within 8 seconds, of 605 nearer to her level 324. Whether it sees her tells less:
    11 of the 48 that did came. `rt_life_47` stood under a Mud Crab on a rock for two fights of 45 seconds
    without a blow: it was 240 above her, and nearer than CLOSE (AI-720)."""
    pos, spot = obs.get("pos"), actor.get("pos")
    if not pos or not spot:
        return False
    up = abs(spot[2] - pos[2])
    return up > STOREY and math.dist(pos[:3], spot[:3]) > CLOSE or up > max(
        OVERHEAD, math.dist(pos[:2], spot[:2]))


def _mapped(session: Any, obs: dict[str, Any], spot: list[float]) -> bool:
    """Whether our map of paths leads there without a long way round, a shut door in it or a gate that nobody
    has seen open. The game has looked at the gate: it says that there is no way (AI-877).

    In a room without paths near the enemy neither that map nor the game can tell, and the floor does."""
    from vibqa.play import engagement, skills

    if _same_place(session, obs) and levers.between(session, spot)[0]:
        return False
    pos, grid = obs["pos"], skills.nav_for(session, obs)
    route = grid.anchored_route(list(pos), list(spot)) if hasattr(grid, "anchored_route") else None
    if not (route := route or _over_floor(session, obs, spot)):
        return False
    legs = list(zip([pos, *route[:-1]], route, strict=True))
    if sum(math.dist(a[:3], b[:3]) for a, b in legs) > DETOUR * math.dist(pos[:3], spot[:3]):
        return False
    shut = [row.get("mid") or row["pos"] for row in obs.get("nearby") or ()
            if row.get("ft") == 24 and row.get("open_state") == 3 and row.get("pos")]
    return not any(engagement._segment_distance(door, a, b) < IN_THE_DOOR for door in shut for a, b in legs)


def _over_floor(session: Any, obs: dict[str, Any], spot: list[float]) -> list[list[float]]:
    """The way there over the floor of a room in which no path leads to this enemy. Empty when there is none.

    Mankar Camoran stood before his throne, 488 units from the last point of any path. vanilla_new_good_056
    ran at him over the open floor, was told that there is no way, and let him heal. Of 182 enemies like
    that in the rooms of 42 sessions, 42 of the 74 with a way over the floor were beside her within 20
    seconds, and 23 of the 108 without one. Under the open sky the floor tells nothing: 5 of 22, 10 of 43."""
    if not P.is_interior(obs):
        return []
    pos, known = obs["pos"], combat_memory(session).floor_ways
    for cell, here, there, way in known:
        if cell == obs.get("cell_id") and math.dist(here, pos[:3]) <= MOVED and math.dist(
                there, spot[:3]) <= MOVED:
            return way
    way = footing.over_floor(session, obs, spot, DETOUR * math.dist(pos[:3], spot[:3]))
    way = [] if way is None else [*way, list(spot)]
    known.append((obs.get("cell_id"), list(pos[:3]), list(spot[:3]), way))
    return way


def _stands_off(session: Any, obs: dict[str, Any], ref: str, actor: dict[str, Any]) -> bool:
    """Whether this enemy and we have been apart for STAND_OFF with nothing coming of it."""
    state = combat_memory(session).stand_offs
    now, pos, spot = obs.get("world_frame"), obs.get("pos"), actor.get("pos")
    if not isinstance(now, int) or not pos or not spot:
        return False
    gap, hp = math.dist(pos[:3], spot[:3]), actor.get("hp")
    row = state.get(ref)
    if row is not None and obs.get("mode", 1) != 1:
        row.update(since=row["since"] + now - row["seen"], seen=now)  # nobody moves while a menu is open
        return row["over"]
    still = bool(row and row["over"]) and abs(spot[2] - pos[2]) > OVERHEAD
    if not (still or apart(obs, actor)) or row is None or not 0 <= now - row["seen"] <= SETTLE:
        state[ref] = {"since": now, "seen": now, "gap": gap, "hp": hp, "over": False}
        return False
    hurt = isinstance(hp, (int, float)) and isinstance(row["hp"], (int, float)) and hp < row["hp"] - 0.5
    # Once let go, only its own steps bring it back: our way may lead past below it.
    if hurt or closing(session, obs, ref) or not row["over"] and gap < row["gap"] - NEARER:
        row.update(since=now, gap=min(gap, row["gap"]), over=False)
    row.update(seen=now, hp=hp, over=row["over"] or now - row["since"] >= STAND_OFF)
    return row["over"]


def _above_her(session: Any, obs: dict[str, Any], ref: str, actor: dict[str, Any]) -> bool:
    """Whether she has no way to this enemy of her companion, who is a storey above or below her. The path
    test of the game is for whom it is after, so our map tells. Four Dremora on the wall of Castle Kvatch
    shot at the soldiers with batch1_knight_083, who went for them 20 times without a swing (AI-872)."""
    rows, now, spot = combat_memory(session).above_her, obs.get("world_frame"), actor.get("pos")
    if not isinstance(now, int) or not obs.get("pos") or not spot or not apart(obs, actor):
        rows.pop(ref, None)
        return False
    row = rows.get(ref)
    if row is None or not 0 <= now - row["at"] < SETTLE:
        row = rows[ref] = {"at": now, "no_way": not _mapped(session, obs, spot)}
    return row["no_way"]


def _live_door_between(session: Any, obs: dict[str, Any], spot: Any) -> bool:
    """Whether a live closed locked door (or any known keyed door) lies between player and `spot`. One that
    leads to another place never does. The exit of the Arena is locked during a match, and sits in the wall.
    Brienne fought along that wall, with the door "between", and broke off six times while they struck her."""
    pos = obs.get("pos")
    if not pos or not spot:
        return False
    dx, dy = spot[0] - pos[0], spot[1] - pos[1]
    seg_sq = dx * dx + dy * dy
    if seg_sq < 1.0:
        return False
    mid_z = 0.5 * (pos[2] + spot[2])
    keyed = combat_memory(session).keyed_doors
    elsewhere = getattr(getattr(session, "names_index", None), "load_doors", None) or ()
    for d in obs.get("nearby") or ():
        if d.get("ft") != 24 or d.get("open_state") != 3:
            continue
        d_ref = P.fmt_id(P.parse_hex_id(d.get("ref")))
        if d.get("locked") != 1 and d_ref not in keyed or d_ref in elsewhere:
            continue
        dp = d.get("mid") or d.get("pos")
        if not dp or abs(dp[2] - mid_z) > STOREY:
            continue
        t = ((dp[0] - pos[0]) * dx + (dp[1] - pos[1]) * dy) / seg_sq
        if not 0.05 < t < 0.95:
            continue
        if math.hypot(dp[0] - (pos[0] + t * dx), dp[1] - (pos[1] + t * dy)) <= IN_THE_DOOR:
            return True
    return False


def _kept_apart(session: Any, obs: dict[str, Any], spot: Any) -> bool:
    """Whether a gate or a door that is taken for shut stands between her and this place."""
    return _live_door_between(session, obs, spot) or _walled_off(session, obs, spot)


def _walled_off(session: Any, obs: dict[str, Any], spot: Any) -> bool:
    """Whether the bars of a gate are between them, or every way there leads through a door that she found
    locked. A line that misses the door says nothing: Raelynn stood right behind the one in Moss Rock Cavern,
    and with each step to the side she counted as an enemy again and ended the walk (AI-1201)."""
    return levers.parts(session, obs.get("pos"), spot) is not None or (
        _same_place(session, obs) and levers.locked_off(session, spot))


def _barred(session: Any, obs: dict[str, Any], ref: str, actor: dict[str, Any]) -> bool:
    """Whether a shut gate keeps their blows from each other. One that landed counts for a while.

    Her wound may be from somebody else, but not from one who would have had to strike through the gate as
    well. Two Deathdealers beat batch1_good_178 from 479 health to 146 at a gate of roots. Each was the excuse
    for the other, and both fights with them ended because "no blow gets through"."""
    rows = combat_memory(session).behind_bars
    now, spot = obs.get("world_frame"), actor.get("pos")
    live_door = isinstance(now, int) and _live_door_between(session, obs, spot)
    if not isinstance(now, int) or not (live_door or _walled_off(session, obs, spot)):
        rows.pop(ref, None)
        return False
    health = obs.get("hp"), actor.get("hp")
    row = rows.setdefault(ref, {"health": health, "landed": -PROVEN})
    prev_us, prev_foe = row["health"]
    now_us, now_foe = health
    foe_hurt = (isinstance(prev_foe, (int, float)) and isinstance(now_foe, (int, float))
                and now_foe < prev_foe - 0.5)
    us_hurt = (isinstance(prev_us, (int, float)) and isinstance(now_us, (int, float))
               and now_us < prev_us - 0.5)
    other_threat = any(
        a.get("hostile") == 1 and not a.get("dead") and P.fmt_id(P.parse_hex_id(a.get("ref"))) != ref
        and P.parse_hex_id(a.get("after")) in (None, 0, P.PLAYER_REF)
        and not _kept_apart(session, obs, a.get("pos"))
        for a in obs.get("nearby") or ()
    )
    if obs.get("pos") and spot and math.dist(obs["pos"][:3], spot[:3]) <= CLOSE and (
        foe_hurt or (us_hurt and P.parse_hex_id(actor.get("after")) == P.PLAYER_REF
                     and not live_door and not other_threat)
    ):
        row["landed"] = now
    row["health"] = health
    return now - row["landed"] >= PROVEN


def over_the_bars(session: Any, ref: Any) -> bool:
    """Whether she can speak to this person from before the locked door that keeps the two apart: they stand
    within her reach of it, or of her. Jorundr of Bruma talks through the bars of the cell. Brienne stood 87
    units away, and heard five times that the only way there is locked."""
    from vibqa.play import skills

    obs = session.cur
    who = next((r for r in P.nearby_raw(obs) if r["ref"] == ref), None) if obs.get("pos") else None
    if not who or who["type"] not in ("NPC_", "CREA") or who.get("dead") or who.get("hostile") == 1:
        return False
    gate = levers.known_shut(session, who["pos"])
    if gate is None or not gate.locked:
        return False
    door = (levers._known(session).get(gate.ref) or {}).get("pos")
    near = skills.PICK_DIST
    return any(math.dist(at[:2], who["pos"][:2]) <= near and abs(at[2] - who["pos"][2]) <= up
               for at, up in ((obs["pos"], near / 2), (door, near)) if at)


def _over_an_edge(session: Any, ref: str, actor: dict[str, Any], no_way: bool) -> bool:
    """Whether this enemy without a way stands where the ground ended before her, and still does. A blow that
    lands shows that the two can fight after all."""
    rows, spot, hp = combat_memory(session).over_edges, actor.get("pos"), actor.get("hp")
    row = rows.get(ref)
    if not no_way or not spot or row and (
            math.dist(row["pos"][:3], spot[:3]) > SETS_OUT or (hp or 0.0) < (row["hp"] or 0.0) - 0.5):
        rows.pop(ref, None)
        return False
    if row is None and getattr(session, "seq", 0) - getattr(session, "_edge_stop", -HELD_BACK) < HELD_BACK:
        rows[ref] = {"pos": spot, "hp": hp}
    return ref in rows


def _same_place(session: Any, obs: dict[str, Any]) -> bool:
    return (getattr(session, "cur", None) or {}).get("cell_id") == obs.get("cell_id")


def _shut_off(session: Any, obs: dict[str, Any], spot: Any) -> bool:
    """Whether a gate that is known to be shut, and that nothing here opens, lies before it."""
    return bool(spot) and _same_place(session, obs) and levers.barred(session, spot) is not None


def observe(session: Any, obs: dict[str, Any] | None) -> None:
    """Mark this observation in place. Called on every game step, before the attacker list reads it."""
    if not isinstance(obs, dict):
        return
    if obs.get("mode", 1) == 1:
        levers.observe_live(session, obs)
    memory = combat_memory(session)
    since = memory.no_way_since
    now, pos = obs.get("world_frame"), obs.get("pos")
    doors = {row["ref"]: row.get("open_state") for row in obs.get("nearby") or () if row.get("ft") == 24}
    shut = memory.shut_doors
    if any(doors.get(ref) in (1, 2) for ref in shut):  # opened, whoever did it: there may be a way now
        since.clear()
        memory.floor_ways.clear()
    memory.shut_doors = {ref for ref, state in doors.items() if state == 3}
    memory.doorways.update(  # see skills.doorway
        (P.fmt_id(P.parse_hex_id(row["ref"])), row["mid"]) for row in obs.get("nearby") or ()
        if row.get("ft") == 24 and row.get("open_state") == 3 and row.get("mid"))
    beside = memory.was_beside
    paths = memory.foe_paths
    seen = set()
    friends = {P.parse_hex_id(a.get("ref")) for a in obs.get("nearby") or ()
               if a.get("ft") in (35, 36) and not a.get("dead") and a.get("hostile") == 0
               and not a.get("hostile_game")}
    with_her = companions.observe(session, obs)
    friends -= combat_memory(session).companions.rise
    for actor in obs.get("nearby") or ():
        ref = P.fmt_id(P.parse_hex_id(actor.get("ref")))
        # The shim tells `los` of whoever runs a combat package, and `act` (from the same shim) of everyone.
        if actor.get("hostile") == 1 and "act" in actor and "los" not in actor:
            actor.update(hostile=0, calm=1)
        elif with_her and companions.an_enemy(session, actor, with_her):
            actor["hostile"] = 1
        if actor.get("hostile") != 1 or actor.get("dead") or "can_reach" not in actor or not ref:
            continue
        seen.add(ref)
        if P.parse_hex_id(actor.get("after")) in with_her:
            actor["at_companion"] = actor["after"]  # hers, however far off (AI-511)
        if isinstance(now, int) and actor.get("pos"):
            paths[ref] = [t for t in paths.get(ref, ()) if 0 <= now - t[0] <= LATELY] + [(now, actor["pos"])]
        spot = actor.get("pos")
        if _barred(session, obs, ref, actor):
            beside.pop(ref, None)
            actor.update(hostile=0, hostile_game=1, away=BEHIND)
            continue
        if _rooted(memory.stands, now, ref, actor):
            beside.pop(ref, None)
            actor.update(hostile=0, hostile_game=1, away=NO_WAY)
            continue
        if pos and spot and math.dist(pos[:3], spot[:3]) <= CLOSE and abs(pos[2] - spot[2]) <= LEVEL:
            beside[ref] = now
        if isinstance(now, int) and 0 <= now - beside.get(ref, -PROVEN) < PROVEN or actor["can_reach"] and (
                not _flickers(session, obs, since.get(ref), spot)):
            since.pop(ref, None)
        elif actor["can_reach"]:
            pass  # as it was settled
        elif isinstance(now, int):
            began = since.get(ref)
            if began:
                began.pop("flag", None)
            if began is None or not 0 <= now - began["at"] <= KEPT:
                began = since[ref] = {"at": now, "pos": spot, "no_way": _shut_off(session, obs, spot),
                                      "track": [], "been": []}
            been = began["been"] = [t for t in began["been"] if now - t[0] <= KEPT] + [(now, spot)]
            track = began["track"] = [t for t in began["track"] if now - t[0] <= LATELY] + [(now, spot)]
            if now - began["at"] >= SETTLE:
                coming = (_nearer(began["pos"], spot, pos) >= COMING
                          or _nearer(track[0][1], spot, pos) >= SETS_OUT) and (
                    _new_ground(been, began["at"], spot, pos))
                no_way = not coming and (
                    _shut_off(session, obs, spot) or not (pos and spot and _mapped(session, obs, spot)))
                since[ref] = {"at": now, "pos": spot, "no_way": no_way, "track": track, "been": been}
        no_way = ref in since and since[ref]["no_way"]
        stands_off = _stands_off(session, obs, ref, actor) or _over_an_edge(session, ref, actor, no_way)
        if actor.get("at_companion") and _above_her(session, obs, ref, actor):
            actor.update(hostile=0, hostile_game=1, away=NO_WAY)
            continue
        if not pos or not actor.get("pos") or actor.get("at_companion") or (
                math.dist(pos[:3], actor["pos"][:3]) <= CLOSE and not stands_off):
            continue
        target = P.parse_hex_id(actor.get("after"))
        if target and target != P.PLAYER_REF:
            why = FRIEND if target in friends else OTHER
        elif no_way:
            why = NO_WAY
        elif stands_off:
            why = STANDS_OFF
        else:
            continue
        actor.update(hostile=0, hostile_game=1, away=why)
    for ref in [r for r, row in since.items() if r not in seen and not (
            row["no_way"] and isinstance(now, int) and 0 <= now - row["at"] <= KEPT)]:
        since.pop(ref)
    for ref in [r for r in paths if r not in seen]:
        paths.pop(ref)
    _who_stays(session, obs)


def _rooted(stands: dict[str, tuple[int, list[float]]], now: Any, ref: str, actor: dict[str, Any]) -> bool:
    """It has not left its spot for ROOTED, does not see her, and the game gives it no way to her."""
    spot = actor.get("pos")
    if actor["can_reach"] or actor.get("los") != 0 or not spot or not isinstance(now, int):
        stands.pop(ref, None)
        return False
    since, where = stands.get(ref, (now, spot))
    if now < since or math.dist(where[:3], spot[:3]) > SETS_OUT:
        since, where = now, spot
    stands[ref] = since, where
    return now - since >= ROOTED


def _who_stays(session: Any, obs: dict[str, Any]) -> None:
    """She went through a door, however she came to it: the enemies that were about her are left behind it."""
    from vibqa.play import duel

    now, pos, memory = obs.get("world_frame"), obs.get("pos"), combat_memory(session)
    if not isinstance(now, int) or not pos or obs.get("mode", 1) != 1:
        return
    here, was = duel.space(obs), memory.about_her
    if was and was[0] != here and was[2] and 0 <= now - was[1] <= KEPT:
        duel.leave_behind(session, was[2], was[0])
        memory.left_when[was[0]] = now
    memory.about_her = here, now, [
        P.fmt_id(P.parse_hex_id(a.get("ref"))) for a in obs.get("nearby") or ()
        if a.get("hostile") == 1 and not a.get("dead") and a.get("pos")
        and math.dist(pos[:3], a["pos"][:3]) <= ABOUT]


def _flickers(session: Any, obs: dict[str, Any], row: dict[str, Any] | None, spot: Any) -> bool:
    """Whether the game says that an enemy has a way, and nothing else speaks against what was settled."""
    now, pos = obs.get("world_frame"), obs.get("pos")
    if not row or not row["no_way"] or not isinstance(now, int) or not pos or not spot or not (
            0 <= now - row["at"] <= KEPT) or math.dist(pos[:3], spot[:3]) <= CLOSE:
        return False
    flag = row.setdefault("flag", {"from": now, "looked": -SETTLE})
    if _new_ground(row["been"], flag["from"], spot, pos):
        return False
    if not 0 <= now - flag["looked"] < SETTLE:
        flag.update(looked=now, way=not _shut_off(session, obs, spot) and _mapped(session, obs, spot))
    return not flag["way"]


def closing(session: Any, obs: dict[str, Any], ref: str) -> bool:
    """Whether this enemy came nearer by its own steps in the last half second."""
    path = combat_memory(session).foe_paths.get(ref) or ()
    return len(path) > 1 and _nearer(path[0][1], path[-1][1], obs.get("pos")) >= SETS_OUT


def away(obs: dict[str, Any] | None, ref: str) -> str | None:
    """Why this enemy is no part of a fight now, or None."""
    want = P.parse_hex_id(ref)
    return next((a.get("away") for a in (obs or {}).get("nearby") or ()
                 if P.parse_hex_id(a.get("ref")) == want), None)


HINTS = {
    NO_WAY: "There is no way between you: it cannot come to you, and you cannot get to it. Leave it and go "
            "on with your route. If it shoots, keep moving. It counts again when it finds a way down.",
    OTHER: "It is after someone else, not you. Leave it unless it turns on you.",
    BEHIND: "A shut gate is between you: no blow gets through, yours or its own. Leave it and go on with "
            "your route. It counts again when it has come round or the gate opens.",
    STANDS_OFF: "It is on another level and neither of you gets any nearer. Do not wait for it or aim at it. "
                "Go on with your route. If it shoots, keep moving. It counts again when it comes.",
}


def refusal(obs: dict[str, Any] | None, ref: str) -> dict[str, Any] | None:
    why = away(obs, ref)
    if why in (None, FRIEND):
        return None
    return {"outcome": "refused", "steps": 0, "frames": 0, "away": why, "hint": HINTS[why]}
