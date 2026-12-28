**Class:** AI Play Issue. **Priority:** low (rare and cheap so far). Not fixed.

## What happens
`batch1_neutral_056` (Veyra, build 397, Fort Blueblood), turns 133-141, one Marauder beside them:

1. Turn 133: `_watch_retreat` says "Do not turn and fight: this fight already went badly ... run straight for a ... door".
2. Turns 138, 139, 140: `travel`, `go_to 0009999A` and `evade` are each refused by `_trapped_flight` with "Running is not working ... Fight". Health 104 -> 93.
3. Turn 141: `attack` kills the Marauder (four potions, health 87 -> 300).

Two separate faults:
- The two hints contradict each other. `_watch_retreat` (`src/vibqa/play/session.py`, about line 2701) goes by "this fight went badly before", `_trapped_flight` (about line 3993) by "escapes keep failing now".
- The pilot's move list still offers moves that `_trapped_flight` will refuse, so each one costs a decision while the enemy hits.

## How often
Counted over the 157 recorded `batch1_*` sessions (`events.jsonl`; a refused escape or walk with a living enemy within 900 units; this counts every refusal of such a move, not only this rule's):
- 16 runs, 20 refusals; 13 of the 16 runs are a single refusal, the longest is the three above.
- 19 health lost in total between the first and the last refusal.
- The next decision was an attack in 8 of 16. After those attacks, 4 kills, 3 low health, 1 timeout.

## If it is taken up
Ask `_trapped_flight` when the move list is built and leave out what it would refuse (keep doors out of the area), and let `_watch_retreat` use the same judgment (`prospects`) for its advice. Worth doing if longer runs of refusals or a death show up.
