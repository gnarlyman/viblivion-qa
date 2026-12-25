# AI-463: An errand is forgotten when something interrupts it

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

Azura wants Glow Dust at dawn or dusk. `shara_after_057` went to the shrine twice without it, `shara_after_058` four times (decisions 14,
51, 82 and 151). Each time the shrine did nothing or missed "the proper offering". She looked into her pack, found no Glow Dust and left.
`onward_try_040` waited for an alchemist to open, could not wait beside an enemy, went into an inn and came back to the shrine without it.

## Cause

The driver sees the goal, its last eight decisions, one note and what is in front of it. The rules ask for an expectation in the note, so
the notes say "Travel should reach the shrine" and never what she is out for. After a talk or a fight the purpose is gone.

## Fix

- The reply may carry an `errand`: what for, what to get or whom to see, where and when. It stands in every observation as `your_errand`
  until she sends another one or "done". It is saved with the game.
- After 40 decisions she is asked whether it still holds.

`errands.py`. Tests: `tests/test_play_errands.py`.
