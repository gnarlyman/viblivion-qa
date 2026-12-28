# Back to the enemies that killed the character: the warning never reached the options

**Classification:** AI Play Issue / choice of places (`rt_play/moves.py`, `play/session.py`). Not a game issue. Seen on build 399.

## What happened
`batch1_good_093` (Elara) died to two Goblin Warlords near Gottlesfont Priory on the way to a patch of Lady's Mantle. In `batch1_good_094`, decisions 129-133, the planner looked for Lady's Mantle again, chose the same area, and met the same two: 457 to 227 health. Elara won in the end.

## Cause
1. The search marked 6 or more of the 8 patches with "Goblin Warlords beat you here before ... Pick another job or place until you are much stronger". The options of rt-play said only "Travel to Lady's Mantle, 3125 m away". The mark was dropped on the way to the choice, for every character.
2. The mark is kept per map cell (4,096 units). The nearest patch stood over the border of the next cell, about 1,200 units from a marked one, and had no mark at all.

The list "places that killed you" was in the prompt, but it names places, and the options named none.

## Fix (PR #151)
- The options to travel to a found place, or through a door, end with "[DANGER: ...]" when the place is marked.
- Outdoors, a place up to 2,000 units from a marked cell is marked too.

A warning and no ban. On the recorded search: 7 of 8 patches marked before, 8 of 8 after.

Tests: `tests/test_play_care.py`, `tests/test_rt_play_life.py`. Live check pending. Not covered: the options "Go on with the quest ...", which show no mark.
