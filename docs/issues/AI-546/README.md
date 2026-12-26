# AI-546: She walked past the lever that opens the rock wall

**AI Play / Navigation** · fixed in code and tests, not yet seen in the game

`rt_shara_06`, Bleak Flats Cave. A rock wall closes the short way through the cave, and a pull lever on Erthor's side opens it. The user, watching:
"it doesn't see the secret switch that opens the rock wall".

The harness knew both, from the game's data. Three things kept it from being used:

- **The list said nothing.** Decision 2 read "Walk to Pull Lever, 91 m away". Now it reads "Walk to Pull Lever, 91 m away, and use it: it
  opens the Rock Wall". A lever that has been used, and a gate that is shut, are no longer offered as places to go.
- **A lever was pulled only when there was no other way.** Here there is one, 14,000 units long. With the wall open it is 9,000. A walk now
  pulls a lever at hand first when that saves 1,500 units and a fifth of the way (`levers.shorter`). When the lever cannot be reached, she takes the
  long way.
- **She walked up to the shut wall and turned round**, on every trip. Routes now go round a shut gate from the start (`levers.shut_off`), and
  through it once she has opened it.

Tried with the path data of that cave: in 14,061 units (she walked 16,903), out 8,940 (she walked 17,580).

Tests: `test_a_lever_at_hand_saves_a_long_way_round`, `test_routes_go_round_a_shut_gate_from_the_start`,
`test_a_lever_that_cannot_be_reached_leaves_her_the_way_round`, `test_a_lever_says_what_it_opens_and_a_shut_gate_is_no_place_to_go`.
