# AI-317: Haiku ran from imps and a troll for 48 turns and died without one swing

- **Domain:** AI Play Issue (`AI-*`), combat tooling (`src/vibqa/play/progress.py`, `session.py`).
- **Session:** Haiku v17cs `20261219_150623_f3eb`, Fort Coldcorn, build 323. Died at model turn 196.

## What happened

- From t149 to t196 every action was `evade`, `retreat`, `heal`, `go_to` a door, `move` or `look`. HP went 135 to 0. It never attacked, although the imps were within reach of a level-6 sword fighter and one was down to 80%.
- `heal` was refused as `unsafe` about ten times (a hostile within 450 units), `retreat` returned `danger`, `evade` returned `hp_drop`, `hostile_near` or `no_option`.
- The harness's "Trapped ... Fight now" alert was in the observation at t162 and t178-t188. Haiku read it and kept running: an alert is advice, and the actions it argued against were still offered.

## Fix (harness)

- `Progress.trapped()`: the trapped test is now a state, re-evaluated on every turn. Failed escapes include `hp_drop`, `hostile_near`, `no_option` and `arrived_no_target`, not only `danger` and `unsafe`. Lookups and menu use (drinking a potion) no longer count as flight.
- `PlaySession._trapped_flight`: while trapped and a hostile is within 450 units, `evade`, `retreat`, `go_to`, `move`, `travel`, `rejoin_path` and `look` are refused. The hint names the nearest foe with its health and says to attack it guarded (or backpedal), and to drink a potion when HP is low. `attack`, `heal` (care's own rules), menus and a `go_to` to a door into another area stay allowed.
- Replayed on the recorded turns, the first refusal comes at t158 (114/154 HP, one imp at 204 units, the other three about 1000 away).

## Related

- [AI-316](../AI-316/README.md): the same fight's door aim left the view on the floor.

## Verification

- `tests/test_play_care.py::test_running_is_refused_once_escapes_keep_failing_with_a_foe_near`; `tests/test_play_progress.py::test_failed_escapes_with_falling_hp_raise_a_trapped_alert_across_doors`. Live check pending.
