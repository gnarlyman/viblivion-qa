"""One arrow at somebody: go near, take the bow in hand, draw it all the way, aim and let go.

For those whom one hit kills (quests/fated.py). A whole fight with a bow is something else.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import bodies, duel, navguide, quest_spots, ranged, shed, skills
from vibqa.play import protocol as P
from vibqa.play.quests import fated

SPEED = 1500.0  # of an arrow from a bow that is drawn all the way, in units per second (fArrowSpeedMult)
FALL = 200.0  # how it sinks, in units per second per second: little, and less with more skill
FULL = 1.9  # seconds the string is held until the arrow flies at its full speed (fArrowBowTimerBase, -Mult)
NEAR, FAR = 150.0, 600.0  # from where she shoots when she cannot walk up to them
WADES = 70.0  # depth of water that she still stands in. Who swims cannot use a bow
ROUND, PLACES = 4000.0, 3  # the longest way to such a place, and how many of them she tries
TICK, AIMED = 8, 5  # frames a step, and the body's action while the arrow lies on the drawn string
MOST = 20 * P.SHIM_FPS  # frames for the whole shot: somebody may walk through it
LANDS = P.SHIM_FPS  # frames until it is known what it did
OFF = 1.5  # degrees past the target that still let go, and more of it the nearer they are
LEFT = 1  # the button as a bit of `keep_buttons`


def _bow(session: Any) -> tuple[str, bool] | None:
    """(name, whether it is in her hand) of the best bow she carries."""
    gear = getattr(session, "apparel", None)
    found = [(bool(row.get("equipped")), bow.damage, bow.name)
             for row in (session.cur.get("possessions") or {}).get("items") or ()
             if gear and (bow := gear.weapons.get(str(row.get("id")))) and bow.skill == "Marksman"]
    return (max(found)[2], max(found)[0]) if found else None


def _holds(session: Any, form: str) -> bool:
    return any(P.fmt_id(P.parse_hex_id(row.get("id"))) == form and row.get("count", 1)
               for row in (session.cur.get("possessions") or {}).get("items") or ())


def of(session: Any, ref: str) -> fated.Fate | None:
    """What kills this one with one hit, if she has it with her for a quest in her log."""
    known = getattr(getattr(session, "quest_uses", None), "fates", None) or {}
    foe = skills._find(session.cur or {}, ref) or {}
    fate = known.get(P.fmt_id(P.parse_hex_id(foe.get("base"))))
    if fate is None or not _holds(session, fate.form):
        return None
    return fate if any(form == fate.quest for form, *_ in quest_spots.open_stages(session)) else None


def plan(session: Any, ref: str, strike: Any) -> Any:
    """What to do about one whom one hit kills, to be called. None: an ordinary fight. `strike`: to go at them
    with what is in her hand."""
    if (fate := of(session, ref)) is None:
        return None
    said = fated.told(fate)
    if fated.dressed(fate, session.cur.get("game_hour")):
        foe = skills._find(session.cur, ref) or {}
        return None if foe.get("hostile") == 1 else lambda: _no(
            f"{said} It is another hour now: wait_hour, find them then, and attack.")
    if not fate.arrow:
        return lambda: _with_blade(session, fate, strike)
    if (bow := _bow(session)) is None:
        return lambda: _no(f"{said} It is an arrow, and she has no bow: buy one, or take an archer's.")
    return lambda: _shoot(session, ref, fate, bow[0])


def _with_blade(session: Any, fate: fated.Fate, strike: Any) -> dict[str, Any]:
    on = shed.put_on(session, fate.name)
    return strike() if on["outcome"] in ("done", "not_needed") else on


def _no(hint: str) -> dict[str, Any]:
    return {"outcome": "refused", "steps": 0, "frames": 0, "hint": hint}


def _water(session: Any) -> float | None:
    world = getattr(session, "world", None)
    return world.water(session.cur.get("cell_id")) if hasattr(world, "water") else None


def _deep(session: Any, p: Any) -> bool:
    """Whether one swims there. The path goes over the top of some water, as if that were a floor."""
    water, land = _water(session), None
    if water is None or p[2] > water + WADES:  # a bridge, a pier
        return False
    if (ground := getattr(session, "ground", None)) is not None and not P.is_interior(session.cur):
        space = P.parse_hex_id(session.world.worldspace(session.cur.get("cell_id")))
        land = ground.height(space, *p[:2])
    return (p[2] if land is None else land) < water - WADES


def _stand(session: Any, at: list[float], tried: list[list[float]]) -> list[float] | None:
    """The nearest place on her paths, not in deep water, from which an arrow reaches `at`."""
    grid = skills.nav_for(session, session.cur)
    return None if grid is None else navguide.nearest_where(
        grid, session.cur["pos"], lambda p: NEAR <= math.dist(p[:2], at[:2]) <= FAR
        and list(p) not in tried and not _deep(session, p), ROUND)


def _aim(session: Any, obs: dict[str, Any], foe: dict[str, Any], pace: tuple[float, float]
         ) -> tuple[float, float, float]:
    """(how far to turn, how far to tilt, distance): to the middle of them, or to what is above the water,
    where they will be when the arrow gets there."""
    me, at = obs["pos"], list(foe["pos"][:3])
    flat = max(1.0, math.dist(me[:2], at[:2]))
    flies = flat / SPEED
    at = [at[0] + pace[0] * flies, at[1] + pace[1] * flies, at[2]]
    up, water = bodies.middle(session, foe, 60.0), _water(session)
    if water is not None:  # a swimmer's head and shoulders
        up = min(max(up, water + 10.0 - at[2]), 1.8 * up)
    rise = at[2] + up + FALL * flies * flies / 2 - (me[2] + skills.EYE_HEIGHT)
    return (P.bearing_deg(me, P.yaw_deg_of(obs) or 0.0, at),
            -math.degrees(math.atan2(rise, flat)) - (P.pitch_deg_of(obs) or 0.0), flat)


def _shoot(session: Any, ref: str, fate: fated.Fate, bow: str) -> dict[str, Any]:
    steps = frames = 0
    before = ranged._name(session)

    def add(part: dict[str, Any]) -> dict[str, Any]:
        nonlocal steps, frames
        steps, frames = steps + int(part.get("steps") or 0), frames + int(part.get("frames") or 0)
        return part

    def step(ticks: int, lines: list[str], held: bool = False) -> dict[str, Any]:
        turn = P.TurnFile(session.seq, ticks, False, lines, keep_buttons=LEFT if held else 0)
        obs = session.step(turn, "bow")
        add({"steps": 1, "frames": obs.get("frames_run")})
        return obs

    def end(outcome: str, **more: Any) -> dict[str, Any]:
        if before and session.cur.get("mode") == 1:
            more["in_hand_again"] = add(shed.put_on(session, before))["outcome"]
        return {"outcome": outcome, "style": "bow", "with": fate.name, "steps": steps, "frames": frames,
                **more}

    def foe() -> dict[str, Any] | None:
        return skills._find(session.cur, ref)

    def far() -> bool:
        return skills.swims(session.cur) or (foe() or {"dist": 0.0})["dist"] > FAR

    if not _deep(session, (foe() or {"pos": session.cur["pos"]})["pos"]):
        add(skills.go_to(session, ref))
    spots: list[list[float]] = []
    while (it := foe()) and far():  # a swimmer, or no way up to them: from a place where she can stand
        spot = _stand(session, it["pos"], spots) if len(spots) < PLACES else None
        if spot is None:
            return end("no_shot", hint=f"She found no place near {fate.who} to stand and shoot from.")
        spots.append(spot)
        add(skills.travel(session, spot))
    if foe() is None:
        return end("gone")
    if session.cur.get("mode") != 1:
        return end("menu_opened")
    for name in (bow, fate.name):
        on = add(shed.put_on(session, name))
        if on["outcome"] not in ("done", "not_needed"):
            return end("not_put_on", hint=f"{name}: {on.get('hint') or on['outcome']}")
    if (session.cur.get("body") or {}).get("weapon_out") != 1:
        dik = P.KEY_DIK["ready"]
        step(40, [f"0 key_down 0x{dik:02X}", f"3 key_up 0x{dik:02X}"])

    start, last, pace, full, held = frames, None, (0.0, 0.0), 0, False
    health = (foe() or {}).get("hp")
    while frames - start < MOST:
        obs, it = session.cur, foe()
        if it is None or it.get("dead") == 1:
            return end("killed" if it else "gone")
        if obs.get("mode") != 1:
            return end("menu_opened")
        if last and frames > last[1]:
            passed = (frames - last[1]) / P.SHIM_FPS
            pace = tuple((new - old) / passed for new, old in zip(it["pos"][:2], last[0], strict=True))
        last = tuple(it["pos"][:2]), frames
        turn, tilt, flat = _aim(session, obs, it, pace)
        good = max(OFF, math.degrees(math.atan2(12.0, flat)))
        ready = full >= FULL * P.SHIM_FPS
        own = {(duel._raw(obs, ref) or {}).get("ref")}  # as the game writes it
        if ready and abs(turn) <= good and abs(tilt) <= good and ranged._clear(
                obs, obs["pos"], it["pos"], own):
            step(3, ["0 mouse_button 0 up"])
            return _landed(session, fate, foe, step, end, health)
        lines, n = skills._mouse_lines(*P.look_counts(turn, tilt))
        ran = frames
        # A drawn string cannot be put back: it is drawn once they stand before her.
        if not held and abs(turn) <= 3 * good and abs(tilt) <= 3 * good:
            held, lines = True, ["0 mouse_button 0 down", *lines]
        step(max(TICK, n), lines, held=held)
        full = full + frames - ran if (session.cur.get("body") or {}).get("act") == AIMED else 0
    return end("no_shot", hint=f"She never had a clear shot at {fate.who}. Try again from nearby.")


def _landed(session: Any, fate: fated.Fate, foe: Any, step: Any, end: Any, health: Any) -> dict[str, Any]:
    for _ in range(LANDS // TICK):
        step(TICK, [])
        if (it := foe()) is None or it.get("dead") == 1:
            return end("killed" if it else "gone")
    now = (foe() or {}).get("hp")
    if isinstance(now, (int, float)) and isinstance(health, (int, float)) and now < health:
        return end("hit", hint=f"The arrow hit {fate.who} and did not kill. {fated.told(fate)}")
    gone = not _holds(session, fate.form)
    return end("missed", hint=f"{fate.who} was not hit." + (
        f" {fate.name} lies where it flew to: find it with survey and take it with loot." if gone else ""))
