# A pile is weighed as one piece, and a Charm is not cast because she stands too far off

**Class:** AI play (harness), looting and talking. 2027-01-01, 03:10 MST.

## 1. A pile is weighed as one piece
`vanilla_new_knight_048` (Mograsha, t509-t524), on the ghost ship with 393.6 of 400 carried. On the way to Varulae the walk took flour, wheat, corn and rice, five at a time, until the load stood at 400.0: "You are over-encumbered". Then the walk was "stuck", the next one "same_blocked_route", `rejoin_path` "stuck", and two more ended in "timeout". It cost two minutes and eight decisions.

The list of a container tells the weight of one piece. `loot.wanted` looked whether one fits, and `take` then took all of them. Five bear pelts of 8 each counted as 8.

**Fix:** `_Pack.how_many`: as many of a pile are taken as leave the free weight free. Things for quests and errands may use it up, and no more than that.

## 2. A Charm out of reach
`batch1_good_214` (Elara, t860): the plan's step was to charm Vinicia Melissaeia, who sells the house on the Waterfront and wants to be liked. Elara stood at the door. The answer was "unavailable ... go up to them first". The next decision was to leave the house, and the house was not bought.

**Fix:** the step walks up to them first, as `ask` does.

## Open
Mograsha carries 393 of 400. Nothing makes a character with so little room get rid of things first.
