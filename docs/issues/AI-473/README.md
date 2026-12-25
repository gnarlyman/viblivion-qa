# AI-473: An enemy counts as out of reach although there is a way

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_059`, decision 68, in Barren Mine. The fight with a goblin shaman ended with "There is no way between you: it cannot come to
you, and you cannot get to it". The shaman stood 779 units away on the same floor. Its second zombie was 99 units from her. She turned to
leave, and the shaman came after her. It cut short five of her next walks.

## Cause

"No way" comes from the game's own path test for that enemy. It fails now and then on open ground. Nothing compared it with the map of paths
that she walks by.

The fight also ended the moment its first target was out of reach, whoever else was on her.

## Fix

- An enemy to whom the map leads within twice the straight distance has a way. A shut door on that way leaves the game's answer standing.
- With another enemy within 300 units the fight goes on.

From the recordings since the game tells about it: 71 such verdicts. In 27 of them the map had a short way, and 17 of these enemies were
beside her within 20 seconds. Where the map had none it was 14 of 44. Seven of 27 fights that ended like this had another enemy within 300
units.

`reach.py`, `duel.py`. Tests: `tests/test_play_reach.py`, `tests/test_duel_chase.py`.
