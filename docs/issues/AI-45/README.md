# ~~AI-45 — Elevated gate pivots could hide a usable route up a ramp~~

_Formerly H-235._

**Harness / QA Runner. Fixed locally in route planning, build 135 (`5a9f1a0`).** In `MQ03_terra_05` the first approach to a Citadel Hall Door in Rending Halls [stopped at a wall](blocked.png). The subsequent survey at turn 474 reported no confirmed path. The driver was able to climb by following individual path nodes and reached [the upper floor](upper.png) at z=513.

The local gate `0001D119` has its pivot at (2092, 1280, 768). It has no paired landing. Replaying from (3035, −311, 1) on the saved grid for `0001D0C7` gave only the goal point. The closest path node sits 34 units away horizontally at z=520. Three links support that floor. With the [updated approach](../../../src/vibqa/play/skills.py) the same route has 11 distinct waypoints ending there. Interaction still requires the live target.

The fallback applies only to known local gates in interiors, with a close, well-supported floor and no plausible second story. [Controls](../../../tests/test_play_vision.py) include a competing level, isolated point, excessive height, unrelated activator and paired load door. The route result is an offline replay. An open gate or safe crossing is a separate gameplay outcome.

## Live arrival and stacked floors

`MQ03_halls_01` reached the upper ramp in two travel decisions, but at turn 182 the observation still described the gate as 249 units overhead. The driver searched for another ramp. Replaying the observation now reports `approach_dz=1` for the gate and `9` for the nearby load door. The actual pivots remain in the observation. The player eventually entered [The Blood Feast upstairs](higher.png) at turn 388.

The opposite error occurred on [turn 441](below.png). The controller tried to aim at a door only 52 horizontal units away. Its landing was 4,483 units overhead. With the recorded pathgrid and pose the walker now returns `wrong_floor` in zero steps there. A connected stair route, an actual pick and a high pivot with a landing on this floor all retain the normal walk or aim behavior.
