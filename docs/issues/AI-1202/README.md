# "Get away" leads back through the door to the enemies just left

**Domain:** AI play, flight (`play/getaway.py`, `play/duel.py`, `play/reach.py`). Found by incident 623.

## What happened
`vanilla_new_good_056` (Brienne) walked out of Vanua (`01001850`) away from five undead at t189, through Wood Door `01001857` into the Shrine of the Crusader, the place the quest asks for. One Dread Zombie (`FF005C60`) followed. At t190 `retreat` from it took the nearest door: straight back to the other four. The note there said "Dread Zombie alone came after you ... the others are not with it", with three of them within 500 units. Brienne lost 161 of 316 health in that step and died in Vanua a minute later.

The rule "a door does not shake off whoever followed through one" was there, but it only knew of enemies left by the escape step itself, not by a walk through a door.

## Fix
- `reach` notes at every change of room which enemies were about: they count as left behind there, however the character came through the door.
- `duel.escape_door` takes no door to a room where enemies were left within the last 3,600 frames.
- The note after an escape counts the other enemies on this side.

## Evidence
150 recent sessions of six careers: `retreat` led back to the room just left 17 times. All 17 ended in "danger", none in "escaped"; with two or more left there it cost up to 197 health. Tests: `tests/test_play_getaway.py`.

## Open
- Earlier in the same incident (t179 to t185) the walk to the shrine was "stuck" three times among six undead on a walkway, with 340 health each and healing themselves.
- "no cure for Astral Vapors" keeps magicka from coming back; the plan used potions for it.

## `rt_play` `withdraw_via_*` follow-up (#505)
- **PR #505** (`ad2437ce9cc885ae4b168bc307a893f93efda296`, unverified live):
  - `RtPilot._withdraw_door(row, seen)` resolves the door ref behind `withdraw_via_*` moves (both `go_to` and crosshair `activate` options via `situation.options` / `last_options` / `target`).
  - `RtPilot._moves` filters those moves after `M.listed(...)` when `duel._back_to_them(s, s.cur, wdoor)` returns `True`, so raw `door_*` rows are not resurrected and `source == "plan"` steps stay untouched.
  - Verified: `ruff check src tests` (`All checks passed!`); 8 `tests/test_rt_play*.py` files (`503 passed, 1 warning in 9.63s`).

**Seen live (2027-01-01, `vanilla_new_good_058` t15, t22):** two flights in the Shrine of the Crusader stayed there and did not lead back to the five undead in Vanua. The way back at t16 came from `withdraw` (closed by agy in #505) and from the flight's own hint "or leave through a door" (removed in #506). Brienne died in 058 and went on from `056_t10988`, saved after the end of the main story; they left Vanua in 059.
