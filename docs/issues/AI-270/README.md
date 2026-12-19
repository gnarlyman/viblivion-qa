# AI-270: Road training with forward-move steps costs one model turn per 3 seconds

_Formerly H-466._

- **Domain:** Harness / QA Runner & Scripts / AI play navigation
- **Status:** Harness fix in place; live check pending.
- **Session:** Haiku v17z `20261218_172709_3d6f`, t39-t150. Also seen in v17u (`20261218_160217_11e1`, about 76 moves).

The model looked for foes for Block practice by issuing `move forward 3000 ms` turns. Each covers a
few seconds of road. `travel` already walks a mapped route on foot and stops with `hostile_near`
when a foe approaches.

## Change

`PlaySession._road_walk_nudge` runs on the turn log. With 6 or more consecutive model `move
forward` actions and no live hostile in view, the observation carries `walking` with the count and
a hint to use `travel` toward a town or site.

Test: `tests/test_play_retreat_chase.py::test_v17z_many_short_forward_walks_suggest_travel`.

## Follow-up: walking back and forth is refused (Haiku v17an)

Haiku v17an (`20261218_210413_8e54`) spent 120 turns within about 1500 units on a mountain road
(z about 14200). It walked forward about 5 moves, hit a dead end, turned back with `rejoin_path`
and walked the same stretch again. The `walking` hint was shown and ignored.

- `PlaySession._aimless_walk` refuses a forward `move` when 15 of the model's last 20 actions were
  forward moves and no hostile is near. The hint says to survey a place and travel to it.
- Test: `test_aimless_forward_walking_is_refused_after_most_recent_turns`. Restarted as Haiku v17ao
  `20261218_211622_f6e6`, from `20261218_205320_2746_t00443`. The v17an run made no new save.

## Follow-up: walking in one small area is refused (Haiku v17ao)

With forward walks refused, Haiku v17ao (`20261218_211622_f6e6`, t47-t58) took the Bruma map
marker `0006557F` for the road. It went to the marker, arrived, stepped forward and went back,
12 turns within about 250 units.

- `PlaySession._circling` refuses `move`, `go_to` and `rejoin_path` when 10 of the model's last
  12 actions were walks, every position in that window lies within 600 units of the others, and
  no hostile is near. The hint says a map marker is not a destination: travel to a farther place,
  or gather, fight or enter a door.
- Test: `test_walking_in_one_small_area_is_refused`. Restarted as Haiku v17ap
  (`20261218_212928_d095`, from `20261218_211622_f6e6_t00408`).

## Follow-up: back steps count too (Haiku v17ap)

Haiku v17ap (`20261218_212928_d095`, t88-t99) got past the forward-only refusal by mixing `back`
moves and `rejoin_path` into its walking near Chorrol's gate. `_aimless_walk` now counts every
`move` and `rejoin_path` and refuses any `move` once 15 of the last 20 actions were walks with no
hostile near. Restarted as Haiku v17aq `20261218_214615_eac6`.
