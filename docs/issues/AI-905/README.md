# {ID}: She sits down for Haskill, listens, and never asks him

**Class:** AI Play Issue (harness). Not a game issue.

## What happened
- `batch1_neutral_117` (Veyra, build 406), t39 to t72: Haskill says "Please, have a seat." She sat three times, listened from the chair twice after two of them, heard nothing, went out and in through the Strange Door, and left without the talk.
- The same in `batch1_good_101` (three times), `batch1_good_102` and `brew_lab_1` t18.
- `batch1_knight_100` t33/t34 and `brew_lab_1` t23 asked from the same chair, and his talk opened at once.

## Cause
1. `SEHaskillScript` repeats the offer only while the player does not sit. Once she sits he says nothing by himself: he has to be spoken to.
2. `seats.sit` ended with the hint "Use listen until they have done or said it".
3. `seated` was missing from the outcomes that the pilot counts as done, so a sit that worked was a failed try.

## Fix
- `sit` with a person within hearing (220 units) waits up to 6 seconds for them to begin, and then asks them from the chair. Someone who speaks first, or is not there yet, is listened to as before.
- `seated` counts as done, and a talk opened that way is kept like any other.

## Checks
- New tests in `tests/test_play_chair.py` and `tests/test_rt_play_life.py` fail on the old code.

## Checked in the game
- `labsit_3` (build 406, from `batch1_neutral_117_t01650`, where she had sat three times without a word): one `sit` opened the talk of Haskill ("Yes. What can I do for you? I imagine you are here about the door?") with his questions to choose from.
