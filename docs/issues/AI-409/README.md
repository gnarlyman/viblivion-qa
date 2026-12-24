# AI-409: Things the game refuses while enemies are near

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

The user: "it has trouble understanding that it can't do certain things while enemies are nearby", and of `life_01_025`: "there a boar
nearby, i thinks it can't reach it".

- 6 of the first 34 decisions of `life_01_025` were refused: "You cannot fast travel with enemies nearby", brewing, repairs.
- Her card said that nobody was near. The harness takes an enemy with no way to her off the list of enemies ([AI-364](../AI-364/README.md)),
  so the boar was gone from it. The game went on counting it.
- `onward_try_027` read "No active hostiles are tracked" and asked for an hour of waiting three times. Each time it was refused.

## What the game asks

It has two different questions, in its own code:

| Refused | Who counts | How near |
|---|---|---|
| The map, brewing, repairs, reading | Whoever is in combat with her, even with no way to her. Whoever flees from her | Any distance. Fleeing: 1,500 units |
| Waiting, sleeping | The same, and anyone who would attack her, whether they have noticed her or not | 3,000 units, indoors 2,000 |

Who would attack comes from the master file: aggression against how they feel about a stranger, as in the game's formula.

## Fix

- One place answers both questions (`foes.blockers`).
- The card has `enemies_near`: who it is, how far off, what the game refuses because of them, and what to do first. With no way between
  them that is "walk on, out of their sight and range", for those who have not noticed her "get 3,000 units away".
- The map, brewing and repairs answer at once, with the same words, instead of opening a menu first. Brewing and repairs are not offered.
- A wait near somebody who has not noticed her is still tried. When the game refuses, the answer names them.
- On a long way the map is looked at again only when nobody is in combat with her any more.

## Checked

| Check | Result |
|---|---|
| Every refusal in the recordings of `life_01`, `onward_try` and `shara_after` | 97 of 108 explained. In the other 11 nobody the harness saw fits |
| Every time the game allowed one of these | 238, and the rule named nobody in any of them |
| `tests/test_play_enemies_near.py`, `tests/test_preparation.py` | The distances, the boar, deer, guards, what is offered |
