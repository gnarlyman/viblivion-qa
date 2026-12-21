# AI-283: A refused heal said "Healed", so the agent kept healing until the run stalled

**AI Play Issue / healing.** Harness fix in place; live check pending.

## Problem

Haiku v17be (`20261219_012106_c8ca`, model turns 182-188, Weatherleah interior) had 82 of 144 health. Two hostile creatures (`FF0013A3`, `FF0013A6`) stood about 123 units away. It asked to heal seven times in a row. No game frames ran, and the session ended `stalled`.

After a refused heal, the "standoff" rule allows the next heal unless the foe is within striking reach (`ATTACK_REACH`, 140 units). Here the foe was at 123 units, so the heal was refused again. But the result still carried the standoff text, "Healed although a foe is in view...". The model read this as healing that sometimes works and kept asking.

## Change

`care.heal` (`src/vibqa/play/care.py`) uses the standoff text only when the heal ran. When a standoff heal is still refused, the result now says: "Heal refused: a foe is N units away, within striking reach. Healing stays refused while it is this close. Fight it (attack), or move away first (retreat, or leave by a door), then heal."

## Verification

`tests/test_play_care.py::test_a_standoff_heal_refused_in_striking_reach_says_refused`. Live check pending.
