# AI-272: A tent door whose reference point is above the centre pole cannot be aimed at

_Formerly H-468._

- **Domain:** Harness / QA Runner & Scripts / AI play navigation
- **Status:** Harness fix in place; live check pending.
- **Session:** DeepSeek v15ay `20261218_181043_b0e3`, stop_reason `stalled` at t50. The agent had
  reached level 5 and was on the main quest at the Kvatch encampment.

Inside Savlian Matius's tent, door `0002A5D8` ("Canvas Tent Door to The West Weald") was 30-69
units away horizontally and 126 above. Every aim, the `go_to` pitch sweep and the model's own
`look` turns put the crosshair on `0002A5CD`, the centre pole (frame `t1235.png` looks up the
pole to the peak). The game places the door's reference at the peak, while the flap is at eye
level on the wall.

## Change

In `skills._aim`, after the usual aim points and sweeps: if a door's reference is more than
`ELEVATED_DOOR_DZ` (100) above the player, the player turns a full circle at eye level in
`RING_LOOKS` (12) looks with `stop_on_target`, and arrives once the crosshair crosses the door.

Test: `tests/test_play_door_approach.py::test_tent_door_with_its_point_above_the_centre_pole_is_found_by_looking_around`.
