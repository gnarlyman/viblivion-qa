# _Search.pick_up and _Search.close hammer Tab 5x on loose-stack QuantityMenu (1016) instead of clicking Ok/Cancel

- **Classification:** Harness / QA / AI Play Issue (`viblivion-qa`) — NOT a game bug (`SleepWaitMenu` `1012` ranges `1..24` normally)
- **Evidence:** `vanilla_new_knight_032` `turns 418-426` (`frames/t0046.webp`, loose stack of `10` Dremora arrows, `bar_x=465.0, bar_w=350.0, knob_x=776.0`) and `turns 445-453` (`5` arrows)

## Root Cause
When activating a loose stack (`>= 3`) directly in 3D world view, Oblivion opens `QuantityMenu` (`1016`, `"How Many?"` with `Ok`/`Cancel` — visually similar to `SleepWaitMenu` `1012`).
1. `_Search.pick_up()` (`src/vibqa/play/loot.py:488-504`) only checks `menu.get("kind") == "book"`, ignoring `menu.get("kind") == "quantity"`.
2. `_Search.close()` (`src/vibqa/play/loot.py:548-562`) presses `Tab` (`loot_close`) 5 times in a row on `mode == 2`; `QuantityMenu` ignores `Tab`, leaving `"How Many?"` frozen on screen until an extra `DecisionMind` turn clicks `Ok`.

## Fix
- Handle `menu.get("kind") == "quantity"` in `_Search.pick_up()` (click `Ok` if `keep` else `Cancel`).
- Handle `cur_menu.get("kind") == "quantity"` in `_Search.close()` (click `Cancel` instead of pressing `Tab`).
- Add `tests/test_loot_loose_quantity.py`.
