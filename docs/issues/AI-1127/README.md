**Classification:** AI Play Issue (the harness knew and did not tell).

**Seen:** `batch1_knight_208` (Urzara), raw incident #404, turns 310-411. Quest "Everything In Its Place": the character wanted to talk to Ranarr-Jo, who was in Kishashi's locked house in Fellmoor. It waited there at 12, 18, 7 and 9 o'clock, came back later, and the session ended as stalled while picking the lock.

**Cause**
- Ranarr-Jo's day in the game data: outside from 0 to 4 every day, outside from 9 to 21 on some days, otherwise in that house. The character had met them outside at 00:46 in the same session.
- The harness has these hours (`world.schedule`, `vision.day_of`), but told them only when a walk ended as `locked_door`. These walks ended as `arrived`, in front of the locked door.
- `day_of` also took the start of the next part of the day as the time they come out. For Ranarr-Jo that can be 21:00, when they go on eating in the same house.

**Fix**
- `vision.day_of` names the next hour at which the person is in another place. Hours that always hold come before hours of "some days".
- `vision.who_is_in`: the note on a locked door says who of those looked for is behind it, their day, and the hour to wait for.

**Evidence:** on the real game data, Ranarr-Jo at 5:00, 10:06, 18:30 and 22:00 gives "until 0"; at 1:00 "until 4". Tests in `tests/test_play_onward.py`.

**Open**
- Not yet seen in a live career.
- `rt_play/moves.py` still offers "If it is a shop, wait until it opens at 9" at private houses, also when it is past 9 (Team 1).
- "Watch for changes at the obstacle" is chosen several times in a row at a locked door.

**`rt_play/moves.py` follow-up (`PR #430`, `efc17129`):**
- Added `_lock_wait_until` parsing `wait_hour with until <H>` from `target.lock_note` and dropped the unconditional `wait_until_9` move whenever `lock_note` gives no wait hour (covered by `test_ai1127_locked_door_wait_move_parses_lock_note_and_drops_when_absent`).

**2027-01-01: the note of #429 never appeared live. Cause: a mistake in #429 itself.** `vision.who_is_in` looked for `via_ref`, which only the printed survey row has. The search itself keeps the door in `getting_there.ref`. The test used the printed form, so it passed. Checked in 15 recent sessions with locked doors: no note at all.

Seen in `batch1_good_212` (stalled) and `batch1_good_213` (incident #505): Elara waited for the trainer Rusia Bradus at 10, 13, 18, 8, 12 and 15 o'clock. Rusia is out from 16 to 18 only.

Fix: compares `getting_there.ref`. On the real game data the door now says "They keep to that place until 16:00 or so ... use wait_hour with until 16".
