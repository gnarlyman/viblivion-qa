**Domain:** Harness / AI play (`src/vibqa/play/skills.py` `shut_to_her`, asked by `duel.escape_door` and others)

## What happens
`vanilla_new_evil_103` (Veyrala), The Fringe, steps 41 and 43: two `retreat`s from the Gatekeeper `000435B7` ended `escape_stuck`. Both ran to the Dementia Entrance `00016FE5`. That gate stays locked until the Gatekeeper is dead. Veyrala stood before it in a dead end and died (turn 1485).

## Cause
`escape_door` takes the nearest door that is not "shut to her". A door counts as shut only once the character has tried it. The running game tells it for every door nearby: `locked: 1, lock_level: 100, key: 000120FC`. Nobody read that here.

## Fix
`shut_to_her` believes the game's live word on the lock, and asks for the key that it names.

The armor at 12 percent played its part too: AI-1223.

## 2027-01-01: the dead-end half is dropped after measuring

634 recorded flights of 140 sessions: 41 ended badly within six decisions. Only 3 of them (`escape_stuck`) ran into a dead end, all at the same locked gate of the Gatekeeper's yard, which the lock half (#531) now rules out. A rule of its own for dead ends is not worth its cost.

What does matter, for AI-1083: in 107 flights the enemy kept up all the way ("It kept up with you"), and 16 of those ended badly, often after 100 to 180 steps of running. That is 40 % of all flights that ended badly.
