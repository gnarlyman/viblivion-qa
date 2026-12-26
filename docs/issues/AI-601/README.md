# AI-601: She waited for a guard behind a shut gate

**AI Play** · fixed · seen in `rt_life_10`, 826 to 879 s

In the shrine's antechamber a guard walked about behind a gate. Mazgra attacked, waited at the corner for the guard to come round, ran at the gate, and did it all again: 55 seconds without a blow. The gate's lever was 23 m away.

**Cause:** walks know the gates of a place, their levers, and which are shut (AI-426, AI-573). Fights did not. Out of sight meant "round the corner".

**Fix:** while the enemy is out of sight and no other is near, a fight looks for a gate on the only way to it, once a second.

- A gate that may be shut: she does not wait at the corner, she goes to see.
- A gate that is shut: the fight ends there and says which lever opens it, or that none is known on this side.

Tests: `tests/test_play_levers.py` (`test_an_enemy_behind_a_gate_is_told_from_one_round_the_corner`), `tests/test_duel_chase.py` (`test_a_shut_gate_between_them_ends_the_fight`).
