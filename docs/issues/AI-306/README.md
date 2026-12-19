# AI-306: healing in an archer's sight instead of breaking line of sight

- **Domain:** AI Play / combat care (`src/vibqa/play/danger.py::engagement`)
- **Status:** Harness fix in place; live check pending.
- **Seen in:** Haiku v17ce `20261219_095957_45b0`, build 135, in the open world near Gweden Farm, t1003-t1084.

## What happened

- After the Bandit fight, a Bandit Bowman (`FF00174F`) at about 1000 units kept shooting. Steel Arrows lay all around the player.
- Haiku chose `heal` more than 10 times at 11-22 HP. Each partial heal was followed by about 6 HP of arrow damage.
- The low-HP engagement advice said "Heal if a cast can land, otherwise leave along the way you came". Haiku read that as permission to keep healing.

## Fix

- When HP is below half and the nearest hostile is at least `RANGED_DIST = 600` units away, the advice now says: if HP is still dropping, it is shooting; healing in its sight loses as fast as it gains; first break its line of sight (go indoors, or behind a building, rock or hill, using evade's cover) or get well out of range, then heal.

## Verification

- `tests/test_play_care.py::test_low_hp_with_a_far_foe_says_break_line_of_sight_before_healing`. Full suite: 2657 passed; ruff clean.
