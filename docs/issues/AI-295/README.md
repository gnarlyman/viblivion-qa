# AI-295: sneak presses inside the feeding animation did nothing, and the run stalled

- **Domain:** AI Play / interaction (`src/vibqa/play/session.py`)
- **Status:** FIXED in the QA harness (`af09c1f`), verified live.
- **Seen in:** DeepSeek v15ct, `20261219_071747_bd7e`, model turns 345-357 (build 135, goal `kvatch_gear`). The run ended `stalled`.

## What happened

- Turns 345-347: DeepSeek used the new `asleep` mark (AI-294). It walked to sleeping Huurwen, sneak-activated her, and chose Feed. Vampirism had already dropped from 100 to 50 earlier in the run.
- Turn 348: it opened the wait menu. After that it planned to feed again.
- Turn 351: its `go_to` Huurwen was refused by the lesson-price gate (AI-251). Huurwen is a Block trainer whose 200-gold price it had read, and it carried 122.
- Turns 350-356: it pressed `sneak` six times. Each press runs 30 frames. The game was in normal play with no menu open, but `body.sneaking` stayed 0 before and after every press: the feeding animation locks the controls. The session stalled.

## Fix

- `PlaySession._menu_select_then_settle`: when the chosen option is labelled `Feed` and the click lands, run `FEED_SETTLE_FRAMES` (8 seconds) so the animation ends before the next turn. The result says `fed`.
- `PlaySession._unaffordable_trainer`: a trainer marked `asleep` is not refused. Walking to a sleeper is for feeding, not a lesson.

## Verification

- Test: `tests/test_play_care.py::test_feeding_waits_out_the_animation_and_a_sleeping_trainer_is_not_refused`.
- **Verified live:** DeepSeek v15cu (`20261219_074607_c95d`) fed with the settle in place; `fed` appears in 4 of its turn records, and Vampirism went 50 -> 25 by model turn 135. It then went back to paid work.
