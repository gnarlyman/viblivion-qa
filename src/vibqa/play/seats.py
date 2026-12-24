"""Sitting down, as people ask for (AI-384). Baurus says "Sit down" and tells nothing until it is done, and so
does the sponsor in the sewers. shara_after_009 needed twelve decisions for a stool two steps away, and
shara_after_010 ended before it with the stool out of the picture."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P
from vibqa.play import skills, vision

SEAT_RANGE = 1200.0
SEAT_TAKEN = 50.0  # somebody this near its middle is on it
SEAT_FLOOR = 90.0
SEATS_TRIED = 3
SETTLE_STEPS = 12  # half seconds until the game has her seated
NEXT_SEAT = ("arrived_no_target", "stuck", "same_blocked_route", "no_safe_route", "wrong_floor")


def _taken(session: Any, seat: dict[str, Any]) -> bool:
    at = seat["pos"]
    return any(
        r["type"] in ("NPC_", "CREA") and not r["dead"]
        and math.dist(r["pos"][:2], at[:2]) < SEAT_TAKEN and abs(r["pos"][2] - at[2]) < SEAT_FLOOR
        for r in P.nearby_raw(session.cur))


def free(session: Any, ref: str | None = None) -> list[dict[str, Any]]:
    """Free seats on this floor, the nearest first: to `ref` if that person is here, or else to her."""
    obs, world = session.cur, getattr(session, "world", None)
    cell, pos = P.fmt_id(P.parse_hex_id(obs.get("cell_id"))), obs.get("pos")
    if not cell or not pos or not hasattr(world, "seats"):
        return []
    whom = next((r["pos"] for r in P.nearby_raw(obs) if ref and r["ref"] == ref), pos)
    rows = [
        s for s in world.seats(cell)
        if s["ref"] != ref and math.dist(s["pos"][:2], pos[:2]) <= SEAT_RANGE
        and abs(s["pos"][2] - pos[2]) <= SEAT_FLOOR and not _taken(session, s)]
    return sorted(rows, key=lambda s: math.dist(s["pos"], whom))


def sit(session: Any, ref: str | None = None) -> dict[str, Any]:
    if skills.seated(session.cur):
        return {"outcome": "seated", "steps": 0, "frames": 0, "hint": "You are sitting already."}
    steps = frames = 0
    rows = free(session, ref)
    if not rows:
        return {"outcome": "no_free_seat", "steps": 0, "frames": 0,
                "hint": "No free seat is known here. If someone asked you to sit, look for one."}
    for seat in rows[:SEATS_TRIED]:
        out = vision.approach(session, {**seat, "can_approach": True})
        steps, frames = steps + out["steps"], frames + out["frames"]
        if out["outcome"] in NEXT_SEAT:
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
            return {"outcome": "seated", "steps": steps, "frames": frames, "seat": seat["name"],
                    "hint": "You sit. Use listen until they have done or said it. "
                            "Anything done on foot gets you up."}
    return {"outcome": "no_free_seat", "steps": steps, "frames": frames,
            "hint": f"Tried {min(len(rows), SEATS_TRIED)} seats and could not use one."}
