# ~~AI-47 — Arrival saves missed pursuit through an interior door~~

_Formerly H-237._

**Harness / QA Runner. Fixed locally on build 135 (`5a9f1a0`).** In `20261215_201230_e1ff` a living hostile scamp (`FF000991`) disappeared briefly when the player went through the door between The Blood Feast and Rending Halls. The harness took a checkpoint during that gap three times.

| Crossing turn | Arrival frame | Save turn | HP | First subsequent decision showing the same hostile | Frame |
| --- | --- | --- | --- | --- | --- |
| 1446 | 41503 | 1447 | 29 | 1450 | 41626 |
| 1454 | 41662 | 1455 | 29 | 1462 | 41913 |
| 1466 | 41945 | 1467 | 36 | [1470](pursuit.png) | 42068 |

Each save input came 31 frames after arrival. The [checkpoint guard](../../../src/vibqa/play/danger.py) remembers observed living hostiles within the usual checkpoint radius on the departing side of an interior transition. It warns the driver and defers new saves for up to four seconds of game time. It sends no inputs. The existing proximity check still applies when the timer expires. These earlier saves remain available, but use `20261215_201230_e1ff_t01351` for a full-health retry.

[Transition controls](../../../tests/test_play_danger.py) cover dead, friendly and distant actors, other floors, exterior movement, frame discontinuities and observed deaths. The [session test](../../../tests/test_play_checkpoints.py) checks the delayed save and ordinary checkpoint path. A late or unseen pursuer could still get through.

In `MQ03_supply_03` the scamp `FF0009D1` was 998 horizontal units away on turn 677 outside The Blood Feast. Turn 678 warned about pursuit despite an empty list of hostiles on arrival. By turn 686 the same scamp was 55 units away inside the tower. The pending arrival save waited until after the [kill](pursuer.png) on turn 743. Node `MQ03_supply_03_t00744` records the delay.
