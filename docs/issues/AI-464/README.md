# AI-464: She fights ghosts and wisps with a weapon that does nothing to them

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`onward_try_040`, decision 145, at Azura's shrine. 23 swings at a Will-o-the-Wisp in 262 seconds. It lost nothing, she went from 236 health
to 74, and she drank 36 potions, 28 of them for health. "Your attack has no effect." stood on the screen again and again. A Silver
Shortsword lay in her pack.

## Cause

At 100 percent resistance to normal weapons a blow does nothing, unless the weapon is silver, Daedric or bound, or its enchantment has
charge (`Actor::AttackHandling`). Ghosts, wraiths and wisps have that. The harness chose the best sword by its damage. It did not look at
the enemy's traits and did not read the message.

## Fix

- 46 kinds of enemies with this trait are read from the game data, and the flag of the weapons too.
- Against them she draws the best silver weapon she carries, else an enchanted one.
- With none of these the fight is not begun. She is told why, and no fight with that enemy is proposed.
- The message ends a duel at once, whatever the data say. She takes another weapon, or leaves.
- She keeps one such weapon, and takes the first one she finds. The card says which of hers hurt ghosts.

`immunity.py`. Tests: `tests/test_play_immunity.py`.
