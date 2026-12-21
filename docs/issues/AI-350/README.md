# AI-350: The trapped rule froze the agent next to foes it would not fight

**Classification:** AI Play Issue / action checks (`src/vibqa/play/session.py`).
**Status:** Harness fix in place; live check pending.

## Evidence

Haiku `20261219_232724_c88a` (build 323, restarted from `20261219_230557_e819_t02427` with AI-349) died in 38 model turns near Grayrock Cave.

- t53: attacked an Imp (`FF001E67`, base `0001E649`) and broke off at `hp_low`. Then a Troll (`FF001E68`, base `00002DBC`) followed it through the cave door.
- t99-t131: the trapped rule (AI-317) refused `move` and `retreat` 9 times ("Running is not working"). Haiku never attacked: it healed (`unsafe`), waited and tried to move again, losing 39 -> 0 HP.
- Both foes stayed at full health. Haiku's fight memory already listed the Troll and the Imp as too strong.
- AI-349 never fired, because there was no attack on the Troll in this run.

## Fix

- `PlaySession._trapped_standoff`: if 3 of the last 6 model turns were trapped refusals and none of them was an attack, running is allowed again. Standing still while being hit is worse than running.
- `_regenerates` (AI-349) now also stores `regenerates: true` on the foe's kind in `too_strong` and the per-agent fight memory, and `_load_fight_memory` keeps it. A later session does not force a fight with that kind either. A later "losing" verdict keeps the flag.

Tests: `tests/test_play_retreat_chase.py` (`test_c88a_standoff_lets_the_agent_run_after_three_trapped_refusals_without_an_attack`, and the AI-349 test checks the stored kind).