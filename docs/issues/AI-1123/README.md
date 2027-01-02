# The search shows containers she has just searched, and she goes back to them

**Class:** AI play (harness), `play/vision.py` `_survey`. Raw incident #400, `batch1_knight_208`.

Urzara needs a fifth Flawless Pearl for the quest "Brithaur". `survey Clams` shows eight beds, the nearest first.
After seven were searched they still filled the list, without a word about it: beds further away never came up,
and Urzara swam back to `000A7ACB` (turns 41-43), which had been searched at turn 33.

The harness knows them: the save holds 2,395 searched containers with their hours, and `loot` turns her away
from them. The search did not ask.

**Fix:** what she searched within the last three days is left out while others of that name are left. Beside her it
stays on the list, last and marked. Asked for by its number it is shown as before. Her own storage and what a
script fills again are never left out.

**Open:** the Flawless Pearl `0008F571` in Bliss lies 377 units above the street. No way up is known (`wrong_floor`,
turn 56), and it is still offered. The quest itself rests after 160 decisions without news (AI-1119).

## Another thing nobody can reach (2027-01-02, Urzara)
Flawless Pearl `0008F571` in Bliss at (42149, 23525, 3665) lies 374 units above the street and no way leads there, yet it is offered. Idea: `footing.in_reach` decides whether a loose thing outdoors is offered at all.
