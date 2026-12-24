# AI-419: The heal after a fight drank a potion at 181 of 200 health in a quest part

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`onward_try_031`, decisions 5 to 7, in the plaza of Kvatch: 158 of 200 health, the Clannfear dead, and the game refused to wait because
other enemies were near. One decision cast a spell by hand, one looked the spell up, and the third asked for a heal. That heal cast
Heal Minor Wounds once and then drank a Potion of Healing at 181 of 200 health.

## Cause

AI-415 brought the rule on potions into every part of a career, but only for the potions she picks herself. The automatic heal had its own
copy of the question and still asked whether this part prepares her for Kvatch. Other rules did the same:

| Rule | In a quest part before |
|---|---|
| A potion only for the nearly dead, in the automatic heal | a potion as soon as magicka ran short |
| Heal by magic where the game refuses to wait | the wait failed and nothing else happened |
| One walk lasts up to 30 seconds | 8 seconds, then another decision |
| A save after 8 decisions without one | only after a fight or an event |
| Weak archers are run down | she stood and blocked |
| At a trap: walk on when healthy | no advice |

## Fix

All of them ask one question now, `preparation.career`: is this a character's own career, in whichever part. The storage record (AI-417)
uses it too. What stays with the preparing parts is what belongs there: training weapons, the readiness list, gathering, trade during talks.

Tests: `tests/test_preparation.py`, `tests/test_play_care.py`.
