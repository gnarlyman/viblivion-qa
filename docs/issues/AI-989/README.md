**Classification:** **AI Play Issue (`AI-*` in `viblivion-qa`)** — critical regression introduced by `#207` (and missed by `#215` / `AI-921`).

## Summary

On Build `#408`, every fresh `new_game` career (`vanilla_new_good`, `vanilla_new_knight`, `vanilla_new_evil`) stalled identically at `turn=101` (`0` tokens, `wall_s=108s`, `virtual_ms=50500`) on Oblivion's title screen (`MainMenu`, `top_menu=1044`, `kind="title"`).

## Root Cause

`src/vibqa/rt_play/pilot.py:548-550` unconditionally excludes `"title"` from `owned`:

```python
known = kind and kind == V3.MENU_NAMES.get(top)
owned = (top is None and kind == "dialogue") or (
    known and kind not in ("pause", "title", "message", "generic"))
```

Because `owned` is `False` on `top_menu=1044`, `Arbiter.preempt` (`src/vibqa/play/brain/arbiter.py:255`) classifies `MainMenu` as `"unexpected menu"` and emits `{"type": "press", "key": "tab"}` 101 times instead of letting the driver select `"New"`.

Offline replay across all `91` menu decision turns of `start_03_001` (complete recorded `new_game` tutorial run) confirmed `90/91` menus pass `_preempt` and **only** turn `2` (`top_menu=1044`, `kind="title"`, pre-world-entry) was blocked.

## Fix Plan

In `RtPilot._preempt`, delegate `top == 1044` (`known == True`, `kind == "title"`) to the driver **only while `not getattr(s, "_entered_world", True)`** (fresh `new_game` startup before entering `Imperial Prison`), keeping `top == 1044` preempted once the player has entered the world (`_entered_world == True`). Add a unit regression test in `tests/test_play_replay_gate.py`.
