"""To end a fight with a friend (AI-614).

rt_shara_16 went through an Oblivion Gate to save Farwil Indarys. Her blow at a Dremora landed on Farwil in
the moment the Dremora died. The game forgives a friend's blow only during a fight with somebody else, so
Farwil turned on her, and she killed them like any other enemy.

The game has a way out (TESNPC.cpp, Activate): shield up, use the one who attacks. They stop when they like
the player well enough for how aggressive they are.
"""

from __future__ import annotations

from typing import Any

from vibqa.play import companions
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

NEAR = 140.0  # units from which the crosshair can use somebody
STEPS = 60
ASKS = 5  # times the word is said in one go
TRIES = 3  # and how often she tries it with the same person
FAR = 1500.0
SHIELD = 1  # the right mouse button
HINT = ("This is no enemy: her own blow hit them, or she stayed in their home. She does not kill them. They "
        "have not accepted her peace: get away from them.")


def due(session: Any, obs: dict[str, Any]) -> str | None:
    """The friend to make peace with now."""
    tried = world_memory(session).truces
    return next((ref for ref, dist in companions.turned(session, obs)
                 if dist <= FAR and tried.get(ref, 0) < TRIES), None)


def offer(session: Any, ref: str) -> dict[str, Any]:
    """Walk up behind the shield and yield. Ends `accepted`, `refused_peace`, `lost` or `menu_opened`."""
    from vibqa.play import skills

    tried = world_memory(session).truces
    tried[ref] = tried.get(ref, 0) + 1
    steps = frames = asked = 0

    def done(outcome: str, **more: Any) -> dict[str, Any]:
        return {"outcome": outcome, "ref": ref, "asked": asked, "steps": steps, "frames": frames, **more}

    while steps < STEPS and asked < ASKS:
        obs = session.cur
        if obs.get("mode", 1) != 1:
            return done("menu_opened")
        row = next((r for r in P.nearby_raw(obs) if r["ref"] == ref), None)
        if row is None or row.get("dead"):
            return done("lost")
        if row.get("hostile") != 1:
            companions.at_peace(session, ref)
            return done("accepted")
        yaw = P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0.0, row["pos"])
        pitch = skills.aim_pitch_deg(obs, row, row["dist"])
        look = P.look_counts(max(-60.0, min(60.0, yaw)), max(-30.0, min(30.0, pitch)))
        lines, n = skills._mouse_lines(*look)
        size = max(n + 2, 12)
        if skills._target_ref(obs) == ref and row["dist"] <= NEAR and abs(yaw) < 15.0:
            use, size = P.KEY_DIK["activate"], n + 40
            lines += [f"{n + 8} key_down 0x{use:02X}", f"{n + 8 + P.TAP_DOWN_FRAMES} key_up 0x{use:02X}"]
            asked += 1
        elif row["dist"] > NEAR * 0.7:
            walk = P.KEY_DIK["forward"]
            lines += [f"0 key_down 0x{walk:02X}", f"{size - 1} key_up 0x{walk:02X}"]
        lines += [f"0 mouse_button {SHIELD} down", f"{size - 1} mouse_button {SHIELD} up"]
        after = session.step(P.TurnFile(seq=session.seq, frames=size, stop_on_target=False,
                                        lines=sorted(lines, key=skills._frame_of)), "yield")
        steps += 1
        frames += int(after.get("frames_run", 0))
    row = next((r for r in P.nearby_raw(session.cur) if r["ref"] == ref), None)
    if row is not None and row.get("hostile") != 1 and not row.get("dead"):
        companions.at_peace(session, ref)
        return done("accepted")
    return done("refused_peace", hint=HINT)

