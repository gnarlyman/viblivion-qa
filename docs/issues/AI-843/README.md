**Classification:** AI Play Issue (`AI-*`), harness code. Not a game bug. Reported by the planner (incident #12), seen on build 397.

## What happens
"Through A Nightmare, Darkly": Kud-Ei gives the Dreamworld Amulet (`0002CDC6`), and one has to sleep while wearing it. `batch1_good_054` got the amulet at turn 158 and slept twice without it (turns 171 and 176). Nothing happened, and the planner put the quest off.

The planner knew. Its plans say "equip the Dreamworld Amulet" at turns 158, 160, 166, 169 and 177, and at 169 "confirmed UNEQUIPPED. Replace the Base Necklace of the Sea".

## Cause
There is no step for it. The planner's list of actions (`rt_play/minds.py`) has `drink`, `drop`, `buy` and others, but nothing that puts on a named thing, and the decision model is offered no such move. So the wish could only stand in the text.

`MS05DreamworldAmuletScript` sends the player to the dream only if `OnEquip` has run.

## Fix to make
A step `wear {"item"}` that puts on one carried thing by its name, for every character and driver. What it displaces goes back on when the quest no longer needs the other. Any quest that wants something worn needs this.

## Verified 2026-12-27
Merged in PR #110 (`7521b702`). Replay `lab_ai843`, build 398: the `wear` step put on the Dreamworld Amulet, and resting then took her into the dream world.

## Confirmed in a career 2026-12-28
`batch1_good_067` turn 1167: the `wear` step put on the Dreamworld Amulet by itself. `batch1_good_068` model turn 39: resting in Henantier's House led into the dream world, build 398.
