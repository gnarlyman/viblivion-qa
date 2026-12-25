# AI-471: Loose food overloads her

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`life_01_037`, decision 79. With 17 to spare she took two watermelons and two pumpkins from a field, five each, and was over-encumbered.

## Cause

Weights came from the price list of goods, which leaves ingredients out. What lay loose counted as weightless. Gathering did not look at
weights at all.

## Fix

- The weight of every thing that can be carried is read from the game data.
- An ingredient heavier than 2 is not gathered for brewing: Cheese Wheel, Pumpkin, Watermelon, Ogre's Teeth, Human Heart, Minotaur Horn.
  When she asks for one by name she gets it.
- Plants, loose things and what grows by the way are left when they do not fit.

The 3,098 weights that both lists have are the same.

`commerce.py`, `loot.py`, `gather.py`, `wayside.py`, `preparation.py`, `belongings.py`. Tests: `tests/test_play_gather.py`.
