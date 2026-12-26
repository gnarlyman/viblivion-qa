# AI-619: She ran to and fro in a fight, and walked over an edge while casting

**AI Play** · fixed · seen in `rt_shara_20`, turns 289 to 356 and 1224 to 1275

Shara and two friends fought three Dremora on a walkway in the Realm of Oblivion. Both friends died and she ended in a hollow by the lava.

- **To and fro:** she ran at an archer and planned the way anew at every step. A way begins at the nearest path point, and that lay behind her. She turned round, went back to it, turned again, for 11 seconds. The fight itself had the same fault once (AI-402); the run at an archer had kept it. Both now leave out the points already passed.
- **Over the edge:** a Dremora stood on the slope 240 to 320 units below. She healed herself and kept walking forward during the spell. The check for edges does not hold back a step forward in a blow, and a spell counts as one. Now a step forward over an edge is refused when the enemy is below, or farther away than 250. An enemy close by on her own level still gets it.

Holding at the edge while friends fight below looked like a fault as well. It is not: there is no path back up from that slope (see AI-620).

Tests: `tests/test_play_climb.py` (`test_a_charge_does_not_turn_back_for_a_point_already_passed`, `test_no_step_over_the_edge_after_a_foe_below`).
