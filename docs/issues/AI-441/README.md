# AI-441: She goes through the pockets of a victim beside the widow and a guard

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_048`, decisions 150 and 151, A Brotherhood Betrayed. The automatic search took what Bradon Lirrian (`00036281`) had on him. "Repeated
tampering with Bradon's corpse is a crime", said the game.

## Fix

- While a living person who is no enemy is near, the automatic search leaves the bodies of people alone, except those of enemies. She can
  still name a body.
- The game calls nobody hostile who is dead. So the harness remembers who was hostile while alive. This also makes her kills count as gains
  (AI-437), which they never did.

`loot.places`, `circles.Gains.foes`. Tests: `tests/test_play_loot.py`, `tests/test_play_circles.py`.
