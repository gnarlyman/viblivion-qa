# AI-285: A vampire waited outdoors into daylight, and the dead player still read full health

**AI Play Issue / survival and death detection.** Harness fixes in place; live check pending. The game behaved as vanilla does (Non-Issue for `viblivion`).

## Problem

DeepSeek v15cg (`20261219_021044_1ab4`, t199-t204) and v15ch (`20261219_021940_b654`, t986-t1018) both did the same thing outside Varel Morvayn's smithy in Anvil:

1. They found the shop closed at night.
2. They opened the Wait menu outdoors and waited 12 hours (v15ch) or 2 hours (v15cg) for it to open.

The character is a **vampire**. Its active effects (spell `0002C2A4`) are `VAMP` 75, `SUDG` 4 (Sun Damage) and `WKFI` -40 (Weakness to Fire). The sun burned it during the wait. v15cg first lost 60 HP during an earlier outdoor wait (t183-t184), then died. v15ch went from full health at 2:20 to dead by 7:20.

The harness missed both deaths:

- After death, the observation's `hp` read 138, and the player's own row also read `hp` 138 / `hp_base` 138. Only its `life` (1, then 2) and `dead` (1) showed the death.
- Every death check tests `hp <= 0`. So the session went on: the driver walked a corpse for up to 30 turns (frames `t0886`-`t0888` show the player's body on the cobbles).
- The game then opened the Load menu, as it does after death. The session stopped with `load_menu`.

At first the Load menu looked like a door or input defect. It is not: frame `t0150` came after a death that had not been noticed.

Nothing in the agent's view said it was a vampire. Active effects were only shown on `consult effects`.

## Change

- **Death detection** (`src/vibqa/play/session.py`): `player_dead(obs)` reads the player's own `nearby` row (ref `00000014`). When it says `dead` 1, `_derive_body` records `hp` as 0 and keeps the reading in `hp_raw`. Every existing `hp <= 0` check now ends the run as `dead`. The breadcrumb audit restores `hp_raw` before comparing with the raw shim sample.
- **Vampirism in view** (`care.vampirism`): when `VAMP` is active, every turn shows `vampirism` with the stage and a rule. By day, stay indoors and never wait, sleep or stand outside; travel at night; fire hurts more; a cure exists. Outdoors in daylight with Sun Damage, it also shows "You are outdoors in daylight and burning. Go inside a building now."
- **Outdoor wait into daylight is refused** (`PlaySession._sun_wait`): a `set_hours` outdoors by a vampire is refused if any part of the wait falls between 5:30 and 20:30. The refusal says to wait inside a building instead.

## Verification

- `tests/test_play_new_game.py::test_a_dead_player_reading_full_health_is_recorded_at_zero`
- `tests/test_play_care.py::test_a_vampire_is_told_and_an_outdoor_wait_into_daylight_is_refused`

Live check pending.
