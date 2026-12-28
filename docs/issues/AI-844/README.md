**Classification:** AI Play Issue (`AI-*`), harness code. Not a game bug. Reported by the planner (incident #11), seen on build 397.

## What happens
"Corruption and Conscience", `batch1_neutral_054`. Garrus accepts the Suspicious Letter at turn 14. From turn 15 the journal hint says again: "It goes on once you have the Suspicious Letter (Cheydinhal Castle Guard Barracks). travel with query ... goes there and takes it." At turn 16 the entry already tells her to meet Garrus at the inn, and the hint still asks for the letter. It is gone at turn 19.

The planner ignored it this time. A plan that follows it goes back to the barracks to steal.

## Cause
`quest_things.waiting` leaves out what she has, and asks the pack. Once handed over, the thing is no longer in the pack, so it counts as missing until the quest's stage is past it.

## Fix to make
A thing that this quest has already taken from her is not waited for any more.

## Fix 2026-12-27
Merged in PR #110 (`7521b702`). No hint any more for a thing that was just handed over. Covered by tests, not replayed in the game.
