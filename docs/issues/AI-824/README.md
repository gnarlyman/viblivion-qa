**Classification:** AI Play Issue (not a game bug)

## What happens
`batch1_knight_048`, turns 30 to 36, build 397. Urzara leaves Gutted Mine for the chapel in Chorrol with `past_enemies`, 150,000 units away. A Clannfear (180 health) follows.

- Eight `hp_drop` events, and the run goes on each time. Health falls from 328 to 140 in about a minute, 22 per bite.
- Only then comes "It keeps up with you ... turn round and fight it".
- Nobody fights it. The next choice is a healing potion with the Clannfear beside her (four more bites, 140 to 50), then retreats and another heal. The Clannfear still has 100% health when she dies.

## Cause
`heels.chaser` weighs the bites of the last ten seconds against at most 20 seconds of running (`AHEAD`). Between two groups of bites she was free for 24 seconds, so the count began anew. By the bites recorded, the rule first holds at 140 health. At the pace of the whole run the way to Chorrol would have cost several times her health, and that was plain by the fifth bite, at 228.

A second part: the plan was to drink Invisibility inside the mine and then leave. Using the door ended it. The planner only noted that on its next plan.

## Next
1. Weigh the whole run too: what this enemy has cost since its first bite, over the way still to go. Check it against the recorded runs that did get through.
2. After the rule has spoken, healing beside that enemy should not be the first choice while it takes more than the potion gives.
3. Say with the potion that using a door or anything else ends Invisibility.
