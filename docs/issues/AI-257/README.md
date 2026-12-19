# ~~AI-257: Witnesses searched for at the wrong hours; no list of missing quest findings~~

_Formerly H-453._

**Classification:** Harness / QA Runner & Scripts / AI play schedules and quests.
**Status:** ~~Fixed in harness (uncommitted, 2026-12-18).~~

## What happened

Canvas the Castle (Chorrol) needs five witness accounts (Orgnolf, Chanel, Orok gro-Ghoth, Bittneld, Laythe Wavrick), then three clues (Paint Stained Carpet, Chanel's Lectern, the painting through the West Tower trap door). The guide passage says all of this, and `survey` finds every object by name in the world data.

- **DeepSeek v15r** (`20261218_085010_50fe`):
  - It surveyed `living Orgnolf` 9 times and `living Chanel` 3 times, mostly at night, while those two sleep in the Private Quarters (00:00-06:00).
  - It went back and forth between the Great Hall and the Private Quarters.
  - It activated the Paint Stained Carpet (record 4585) while accounts were still missing, which does nothing before stage 40.
  - It entered the West Tower looking for Chanel (record 7324) and left without looking for the painting.
  - Its journal stayed on Orok's account from early in the run.
- **Haiku v16u** (`20261218_094009_7f89`) surveyed `living Chanel` 12 times and `living Orgnolf` 10 times. It got Chanel's account.

Schedule leads listed places and hours but not the current time, which places were active, or what to do when none were.

## Fix

**Schedules** (`World.schedule`, `src/vibqa/play/world.py`):
- With a known game hour, the lead now carries `game_time` and a `now` flag on each place.
- When no recorded routine is active, `not_scheduled_now` gives the next window's start (unconditional routines first) and `hours_to_wait`. Its hint says to stop searching room to room, do other tasks or wait with `wait_menu`, then look where the next window starts.
- The wording does not claim "asleep". Bittneld's 10:00-24:00 has no recorded routine, but he is probably on a package type the map does not capture.

**Order-free findings** (`quest_log.findings`, attached by `quest_log.query` to a single-title read):
- Oblivion records order-free findings as the same journal text at several stages: each account at stages 20/22/30/32/35, each clue at 40/50/60.
- Groups of three or more such texts form a set. The save's recorded items give `findings_set.done` and `still_missing` for the first incomplete set that is still reachable.
- Pairs are excluded because they are often alternatives (Paranoia: "meet Glarthir at midnight" or "after the killings").
- In vanilla `Oblivion.esm` only Canvas the Castle qualifies, at any stage.

Real-data check: with Orok recorded, `still_missing` lists Orgnolf, Chanel, Bittneld and Laythe. After all five, it lists the three clues. Orgnolf at 01:00 shows `Castle Chorrol Private Quarters 00:00-06:00 now: true`. Bittneld at 10:00 gets `not_scheduled_now`, next window 00:00.

Tests:
- `tests/test_play_schedules.py::test_off_hours_say_wait_for_the_next_window_instead_of_searching`
- `tests/test_play_quest_log.py::test_order_free_findings_name_what_is_still_missing_then_move_to_the_next_set`

## Not yet verified

No live session has used the new fields.

## Follow-up: an empty current place (AI-251 v17d `20261218_120403_f4a5`)

Haiku waited 6 hours to reach Countess Valga's 06:00-08:00 window, an Eat package at `ChorrolCastleDiningMarker`. At 06:47 she was not in the Great Hall, probably still on her way. The schedule offered no next step, because `not_scheduled_now` covers only hours with no routine. Haiku made 2-3 second waits and moved a few steps until the stall detector ended the run (`stop_reason: stalled`). Her 08:00 throne window was an hour away. `World.schedule` now adds `if_not_seen_now` while a window is active: the next unconditional window's start, the hours to wait, and the place. The empty-survey path already shows it. Test: `test_an_empty_current_place_points_to_the_next_firm_window_not_short_waits`.
