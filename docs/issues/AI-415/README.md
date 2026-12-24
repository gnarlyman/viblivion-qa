# AI-415: In the quest parts she opened her pack for a potion at 42% health, and seven decisions went into the menu

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`onward_try_030`, decisions 5 to 11, inside Kvatch: 84 of 200 health, one Clannfear dead and the next 191 units away. She opened the
inventory for a potion. With the menu open she wrote "No enemy is visible and magicka is full", and wanted to close it and heal with magic.
That was refused, because the potion was what she had opened it for. So she drank it, tried to close the menu again, was refused again,
and left through the magic menu. `onward_try_027`, decisions 55 to 62, was the same.

## Cause

Three rules of her own career were only in force while she prepares for Kvatch and in her own life, not in the quest parts:

- A potion is for the nearly dead (25% health, more with several enemies in reach). Magic heals first.
- With a menu open she is told who still stands there, because a menu hides the list of people and creatures.
- The hints of a shop menu: what to sell, buy and have repaired.

## Fix

All three hold in every part of a career. At 42% health with one enemy no potion is offered, so she fights on: the fight itself heals her
with magic between blows (in decision 12 she went from 119 to 200 health that way).

`preparation.potions_allowed` and `PlaySession._model_obs`. Tests: `tests/test_preparation.py`.
