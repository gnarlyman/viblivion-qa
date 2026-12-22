"""Recognize the skill perk notice that interrupts an AI-352 duel."""

from __future__ import annotations

from typing import Any

from vibqa.play import protocol as P
from vibqa.play import skills, v3


def _promotion(session: Any) -> tuple[str, list[float]] | None:
    """Match both the visible explanation and the actual button. Quest updates share menu 1011."""
    obs = session.cur
    if (
        obs.get("mode") != 2
        or obs.get("fade_lock")
        or (obs.get("menu_class") or obs.get("top_menu")) != 1011
        or not obs.get("menu_tiles_ok")
        or not obs.get("cursor")
    ):
        return None
    tiles = [t for t in obs.get("menu_tiles") or () if v3._shown(t)]
    descriptions = [(t.get("s") or "").strip() for t in tiles if t.get("n") == "skillperk_description"]
    if len(descriptions) != 1 or not descriptions[0]:
        return None
    buttons = [
        t for t in tiles if t.get("n") == "skillperk_ok_button" and t.get("tg") and t.get("id", -1) > 0
    ]
    if len(buttons) != 1:
        return None
    menu = v3.menu_of(obs, width=session.opt.width, height=session.opt.height, clean=True)
    options = (menu or {}).get("options", [])
    if len(options) != 1 or options[0]["label"].casefold() != "ok":
        return None
    if buttons[0]["i"] != options[0]["_tile"]:
        return None
    return descriptions[0], options[0]["_px"]


def dismiss_promotion(session: Any, shield_held: bool) -> tuple[int, int, int, float] | None:
    """Dismiss once and wait for control. Return step, paused frame, active frame and damage counts."""
    initial = _promotion(session)
    if initial is None:
        return None
    steps = paused = frames = 0
    damage = 0.0
    release = ["0 mouse_button 1 up"] if shield_held else []
    if session.cur["cursor"] == [0, 0]:
        # First menu after loading a save: the rendered cursor can be centered despite the zero sample.
        obs = session.step(P.TurnFile(session.seq, 6, False, [*release, "0 mouse_move 1 1"]), "duel_cursor")
        steps += 1
        paused += int(obs.get("frames_run", 0))
        release = []
        if _promotion(session) != initial or obs.get("cursor") == [0, 0]:
            return steps, paused, frames, damage
    cursor = session.cur["cursor"]
    x, y = initial[1]
    dx, dy = round(x - cursor[0]), round(y - cursor[1])
    if abs(dx) < 2 and abs(dy) < 2:
        dx = 2  # Re-pick the button even when the cursor is already centered.
    lines, n = skills._mouse_lines(dx, dy)
    lines.extend((f"{n + 2} mouse_button 0 down", f"{n + 5} mouse_button 0 up"))
    turn = P.TurnFile(session.seq, n + 6 + skills.MENU_SETTLE_FRAMES, False, release + lines)
    hp = session.cur.get("hp")
    obs = session.step(turn, "duel_promotion")
    steps += 1
    paused += int(obs.get("frames_run", 0))
    # A closing notice reports gameplay before the player has control (sig_p17 t2503).
    for _ in range(6):
        if obs.get("mode") != 1 or not obs.get("fade_lock") or (obs.get("hp") or 0) <= 0:
            break
        obs = session.step(P.TurnFile(session.seq, 6, False), "duel_settle")
        steps += 1
        frames += int(obs.get("frames_run", 0))
    if isinstance(hp, (int, float)) and isinstance(obs.get("hp"), (int, float)):
        damage = max(0.0, hp - obs["hp"])
    return steps, paused, frames, damage
