"""Sitting down, as people ask for (AI-384). Baurus says "Sit down" and tells nothing until it is done, and so
does the sponsor in the sewers. shara_after_009 needed twelve decisions for a stool two steps away, and
shara_after_010 ended before it with the stool out of the picture."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P
from vibqa.play import skills, talk, vision
from vibqa.play.combat.movement import WalkResult
from vibqa.play.nav import Way, ask

SEAT_RANGE = 1200.0
SEAT_TAKEN = 50.0  # somebody this near its middle is on it
SEAT_FLOOR = 90.0
SEATS_TRIED = 3
SETTLE_STEPS = 12  # half seconds until the game has her seated
AT_THE_TABLE = 220.0  # as far as someone hears her from her chair: Haskill sits 169 units away
THEIR_TURN_S = 6.0  # so long whoever asked her to sit may take to begin


def _taken(session: Any, seat: dict[str, Any]) -> bool:
    at = seat["pos"]
    return any(
        r["type"] in ("NPC_", "CREA") and not r["dead"]
        and math.dist(r["pos"][:2], at[:2]) < SEAT_TAKEN and abs(r["pos"][2] - at[2]) < SEAT_FLOOR
        for r in P.nearby_raw(session.cur))


def _on_foot(session: Any, seat: dict[str, Any]) -> bool:
    """Whether she can walk to this seat without a door. The sponsor's chair stands below the balcony that
    one of the two doors opens onto: two characters were told there that no seat is known."""
    obs = session.cur
    found = ask.way(session, obs, P.parse_hex_id(obs.get("cell_id")), seat["pos"])
    if found is None:  # no map to ask: what is level with her feet
        return abs(seat["pos"][2] - obs["pos"][2]) <= SEAT_FLOOR
    return isinstance(found, Way) and not found.steps


def free(session: Any, ref: str | None = None) -> list[dict[str, Any]]:
    """Free seats she can walk to, the nearest first: to `ref` if that person is here, or else to her. Those
    on another floor than theirs come last."""
    obs, world = session.cur, getattr(session, "world", None)
    cell, pos = P.fmt_id(P.parse_hex_id(obs.get("cell_id"))), obs.get("pos")
    if not cell or not pos or not hasattr(world, "seats"):
        return []
    whom = next((r["pos"] for r in P.nearby_raw(obs) if ref and r["ref"] == ref), pos)
    rows = [
        s for s in world.seats(cell)
        if s["ref"] != ref and math.dist(s["pos"][:2], pos[:2]) <= SEAT_RANGE
        and not _taken(session, s) and _on_foot(session, s)]
    return sorted(rows, key=lambda s: (abs(s["pos"][2] - whom[2]) > SEAT_FLOOR, math.dist(s["pos"], whom)))


def _talk(session: Any, ref: str | None, sat: dict[str, Any]) -> dict[str, Any]:
    """She sits because `ref` wants it, so hear them, and speak to them if they say nothing. Haskill offers a
    seat and then waits to be asked. In four sessions she only listened from the chair, got up and began
    again. Asking from the chair opened his talk both times it was tried (AI-905)."""
    if not any(r["ref"] == ref and r["type"] in ("NPC_", "CREA") and not r["dead"]
               and r["dist"] <= AT_THE_TABLE for r in P.nearby_raw(session.cur)):
        return sat
    known = len(session.heard)
    out = skills.listen(session, THEIR_TURN_S)
    sat = {**sat, "steps": sat["steps"] + out["steps"], "frames": sat["frames"] + out["frames"]}
    if out["outcome"] != "quiet" or len(session.heard) > known or not skills.seated(session.cur):
        return sat
    out = talk.ask(session, ref)
    return {**out, "seat": sat.get("seat"), "steps": sat["steps"] + out["steps"],
            "frames": sat["frames"] + out["frames"]}


def sit(session: Any, ref: str | None = None) -> dict[str, Any]:
    if skills.seated(session.cur):
        return _talk(session, ref, {
            "outcome": "seated", "steps": 0, "frames": 0, "hint": "You are sitting already."})
    steps = frames = 0
    rows = free(session, ref)
    if not rows:
        return {"outcome": "no_free_seat", "steps": 0, "frames": 0,
                "hint": "No free seat that you can walk to is known here. If someone asked you to sit, "
                        "look for one."}
    for seat in rows[:SEATS_TRIED]:
        out = vision.approach(session, {**seat, "can_approach": True})
        steps, frames = steps + out["steps"], frames + out["frames"]
        if WalkResult.read(out).try_next_seat:
            continue
        if out["outcome"] != "arrived":
            return {**out, "steps": steps, "frames": frames}
        obs = session.step(P.compile_action({"type": "activate"}, session.seq), "sit")
        steps, frames = steps + 1, frames + int(obs.get("frames_run", 0))
        for _ in range(SETTLE_STEPS):
            if skills.seated(obs) or obs.get("mode") != 1:
                break
            obs = session.step(P.compile_action({"type": "wait", "ms": 500}, session.seq), "sit_wait")
            steps, frames = steps + 1, frames + int(obs.get("frames_run", 0))
        if obs.get("mode") != 1:
            return {"outcome": "menu_opened", "steps": steps, "frames": frames}
        if skills.seated(obs):
            return _talk(session, ref, {
                "outcome": "seated", "steps": steps, "frames": frames, "seat": seat["name"],
                "hint": "You sit. Use listen until they have done or said it. If nothing comes, ask them "
                        "from your seat. Anything done on foot gets you up."})
    return {"outcome": "no_free_seat", "steps": steps, "frames": frames,
            "hint": f"Tried {min(len(rows), SEATS_TRIED)} seats and could not use one."}
