# AI-279: Attacks broke off and the agent ran from a nearly dead Imp

**AI Play Issue / combat and recovery.** Harness fix in place; live check pending.

## Problem

Haiku v17ba (`20261218_234505_594b`) died to an Imp. Two attacks stopped at `hp_low` with the Imp at 46% and then 11% health (t688-t701). Haiku then retreated with 7 HP and the Imp killed it at range (t709).

## Change

`skills.attack` keeps fighting past `hp_low` while the foe is at `NEARLY_DEAD` (25%) health or less. `PlaySession._finish_instead` refuses a retreat from a hostile within 400 units at that health, with a hint to finish it.

## Verification

`tests/test_play_retreat_chase.py::test_running_from_a_nearly_dead_close_foe_is_refused`. Live check pending in `20261219_000153_6723`.
