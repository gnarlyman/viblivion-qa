# AI-303: a heal cast during a retreat often never went off, and nothing said so

- **Domain:** AI Play / combat care (`src/vibqa/play/skills.py::retreat`, `care.retreat_healing`)
- **Status:** Harness fix in place; live check pending.
- **Seen in:** Haiku v17cb `20261219_092936_2f2e`, build 135. It died at t866 to the same two Bandits as in AI-302.

## What happened

- With 45-69 magicka and a known heal, Haiku chose `retreat heal=true` six times. Each result carried `healing_attempt`, but magicka rose every time instead of dropping: 66.1→67.4, 61.7→64.3, 45.5→48.5. The heal never went off.
- Retreat pressed cast once and set `cast = True`. A press lost to a hit stagger was never retried, and the model could not tell from the result.
- Over every session on disk, 175 of 446 retreat heal attempts spent no magicka.

## Fix

- Retreat presses cast again until magicka has dropped by at least half the heal's cost. It tries at most `RETREAT_CAST_TRIES = 3` times, `RETREAT_CAST_GAP = 3` steps apart, so a cast already under way is not doubled.
- `healing_attempt` now carries `presses` and `cast_landed`. When the heal did not land, it adds a note: "Your heal did not go off: magicka was not spent. Hits can interrupt a cast. Get out of reach first, or drink a healing potion."

## Verification

- `tests/test_play_vision.py::test_retreat_only_casts_an_affordable_verified_self_heal_while_moving` (two presses when magicka never drops).
- `test_a_retreat_heal_that_spends_magicka_is_not_pressed_again`.
- Full suite: 2654 passed; ruff clean.
