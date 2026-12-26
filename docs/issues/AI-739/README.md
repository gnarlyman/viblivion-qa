# AI-739: She stood in shallow water, and was told that she swims

**Type:** AI Play / Healing, Fights. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_56`.

**Seen:** After a long fall ([AI-732](../AI-732/README.md)) Shara stood in 80 units of lava with 50 of 337 health. Four heals and one hour of rest were refused as "unsafe" within two minutes. Each refusal asked the planner for a new plan.

**Cause:** The harness took any contact with water for swimming. The game reports the two apart (`in_water`, `swimming`). The heal did not say why it was refused.

**What the game allows:**

- In the last 160 sessions 7 of 8 spells went off that were cast while standing in water.
- The rest menu is refused only with the head under water (`PlayerCharacter.cpp`, `sNoWaitUnderWater`).

**Fix, for every character and both drivers:**

- `skills.swims` is true only when she does not stand on the floor. Healing, resting, spells, staffs, blocking, stepping back and waiting go by it.
- The way finding still goes by contact with water, as before.
- A swimmer whose heal is refused is told to go where she can stand.

**Tests:** `tests/test_play_care.py`.
