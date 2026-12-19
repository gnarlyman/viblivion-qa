# ~~AI-50 — A click concealed a successful item transfer~~

_Formerly H-240._

**Harness / QA Runner. Fixed locally on build 135 (`5a9f1a0`).** In Reapers Sprawl, `20261215_204604_768f` selected the [Sigil Keep Key](key.png) on turn 868. The driver saw a successful click and an [empty Weapons tab](empty.png). It looked for the key again on turns 870, 872 and 874. The raw complete inventory samples had 27 rows before the action and 28 after it. The new entry was one key (`00093EF5`).

The [inventory comparison](../../../src/vibqa/play/belongings.py) reports measured changes to the player's stacks after menu selections and drops. The item count remains unknown when either sample is incomplete. Replaying turn 868 gives the key name, delta +1 and count 1. A tab change alone produces no change. The short list gives keys priority, shows up to six items and flags additional changes. Effects like healing still require checking the character's stats.

[Controls](../../../tests/test_play_belongings.py) cover depleted and gained items, stack splits, incomplete inventories, invalid counts, equipment-only changes and a large transfer. This verifies the observation. The effect on future driver choices remains unmeasured.
