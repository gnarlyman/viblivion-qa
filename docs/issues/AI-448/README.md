# AI-448: Three potions in a fight took seven decisions

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`onward_try_037`, decisions 218 to 224, in the shrine of the Mythic Dawn. She had 42 of 219 health and two guards at her back. To drink she
opened the pack, chose the tab, scrolled, drank, drank again, drank a third one and closed the pack.

## Cause

`heal` drinks a potion also with an enemy near, because the pack stops the game. But it drank one only, it did not scroll, and the text
that every decision begins with told her to open the pack herself.

## Fix

- With an enemy near `heal` drinks until she is out of mortal danger: 25 percent of her health, and more with several enemies in reach. That
  is the limit from which she may drink at all. What heals at once comes first. After one that takes its time she stops.
- The note about the potion she carries names the action, `heal`, and the instructions say to use it.

`care._Recovery.potion_under_fire`, `combat_magic.drink_health`, `preparation.nearly_dead`. Tests: `tests/test_play_care.py`,
`tests/test_play_combat_magic.py`.
