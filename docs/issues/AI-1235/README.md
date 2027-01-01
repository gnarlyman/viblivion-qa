# A chase in a fight runs off a slope into a cleft nobody gets out of

**Domain:** AI play (Harness). Elara, `batch1_good_226`, steps 50 to 75, in a Deadlands plane.

- `attack FF010169` (Storm Atronach, tactical) began near (75492, 62074, 854) and ended "unreachable" at (77006, 62108, 393): 460 units lower, in a cleft between rocks.
- From there nothing moved her more than 3 units: seven journeys "stuck" on the spot, `rejoin_path` "stuck", then "no_pathgrid", `move` back, left and right without a step, two `retreat`s on the spot. Climbing found no hold. The frames show rock on all sides.
- Enemies that could not reach her kept the game in battle, so `fast_travel` was refused as well.
- The session ended as "stalled" and the career went back to `batch1_good_226_t05789`.

**Two parts:** (1) a chase keeps to ground from which there is a way back; (2) whoever is wedged for good needs one remedy the game allows (load the last save in the same game), and not seven more journeys.
