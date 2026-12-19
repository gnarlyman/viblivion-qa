"""Bind a spell in the open Magic menu to one of Oblivion's eight quick keys.

PC Oblivion opens the quick-key overlay only while its number key is held. Clicking a magic
row while the overlay is visible calls QuickKeysMenu::AddItemToList rather than selecting the
spell for casting. This helper performs that ordinary input sequence. Later `press quickN`
in gameplay uses the bound slot (Oblivion selects the spell or item); it does not cast the
spell directly.
"""

from __future__ import annotations

from typing import Any

from vibqa.play import protocol as P
from vibqa.play import skills, v3


def bind(session: Any, option: int, slot: int) -> dict[str, Any]:
    """Hold quickN, click Magic menu row option, release, and report what changed."""
    obs = session.cur
    menu = v3.menu_of(obs, width=session.opt.width, height=session.opt.height, clean=True)
    if not menu or menu.get("kind") != "magic":
        return {"outcome": "magic_menu_required", "steps": 0, "frames": 0}
    if not 0 <= option < len(menu["options"]):
        return {"outcome": "no_option", "steps": 0, "frames": 0, "options": len(menu["options"])}
    steps = frames = 0
    if obs.get("cursor") == [0, 0]:
        obs = session.step(P.TurnFile(session.seq, 6, False, ["0 mouse_move 1 1"]), "resolve_cursor")
        steps += 1
        frames += int(obs.get("frames_run", 0))
        menu = v3.menu_of(obs, width=session.opt.width, height=session.opt.height, clean=True)
        if not menu or menu.get("kind") != "magic" or option >= len(menu["options"]):
            return {"outcome": "menu_changed", "steps": steps, "frames": frames}
    row = menu["options"][option]
    before_spell = (obs.get("possessions") or {}).get("selected_spell")
    cur = obs.get("cursor")
    if not cur:
        return {"outcome": "no_cursor", "steps": steps, "frames": frames}
    px = row["_px"]
    dx, dy = int(round(px[0] - float(cur[0]))), int(round(px[1] - float(cur[1])))
    lines, n = skills._mouse_lines(dx, dy, start=8)
    dik = P.KEY_DIK[f"quick{slot}"]
    lines = [
        f"0 key_down 0x{dik:02X}",
        *lines,
        f"{8 + n + 2} mouse_button {skills.LMB} down",
        f"{8 + n + 5} mouse_button {skills.LMB} up",
        f"{8 + n + 12} key_up 0x{dik:02X}",
    ]
    turn = P.TurnFile(
        seq=session.seq, frames=8 + n + 12 + skills.MENU_SETTLE_FRAMES,
        stop_on_target=False, lines=lines,
    )
    after = session.step(turn, "bind_hotkey")
    steps += 1
    frames += int(after.get("frames_run", 0))
    after_spell = (after.get("possessions") or {}).get("selected_spell")
    changed = before_spell != after_spell
    return {
        "outcome": "selected_instead" if changed else "bind_sent",
        "key": f"quick{slot}",
        "slot": slot,
        "label": row.get("label"),
        "selected_spell_changed": changed,
        "check": (
            "The click selected the spell instead of binding it; reopen Magic and check the cursor."
            if changed else
            "Close Magic, then press the quick key and check spell_icon or body equipment to "
            "confirm it selected the spell."
        ),
        "steps": steps,
        "frames": frames,
    }
