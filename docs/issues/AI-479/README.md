# AI-479: Nothing says that the mortar is missing

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`onward_try_023` put its mortar and three other pieces of apparatus into a crate in Undertow Cavern (decision 6) before it went to Kvatch,
and never came back for them. In the sessions 023 to 045 it chose `gather` 22 times and `brew` once. It died to an Ogre Chieftain in session
044 without a healing potion. `onward_try_045` had 11 Aloe Vera Leaves and 11 Lady's Mantle Leaves (decision 16), enough for ten potions,
and gathered on.

## Cause

`brew`, the alchemy guide and the goal said how many plants are needed, and none of them that the tool is missing.

## Fix

`preparation.no_mortar` says it in all of these places, with the way to one: where hers is stored, and that a survey for "Novice Mortar &
Pestle" names the nearest merchant who sells one. While she packs for Kvatch, where she leaves it behind on purpose, nothing is said.

Live: `onward_try_049` had one again and brewed 33 potions of Restore Health at one stop (decision 29).

`preparation.py`, `tracker.py`, `chores.py`. Tests: `tests/test_play_chores.py`.
