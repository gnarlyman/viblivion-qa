# AI-67 · Replanning midway up stairs lost the landing after a hazard warning

_Formerly H-257._

**Harness / QA Runner. Fixed locally on build 135.**

[The walker](../../../src/vibqa/play/skills.py) correctly warned about two fireplaces while approaching Arvena. A fresh route from the stairs picked a path node across the railing. The original leg continued to a landing first. During the ensuing retries the walker also tried to aim from the floor below because the actor was near in horizontal distance. Autonomous `L5_terra_01` eventually reached the actor at turn 388 after numerous manual movement choices.

The walker now retains unfinished interior waypoints when a hazard interrupts a route. A retry must name the same reference from the same physical observation, cell and position. A physical action in between invalidates it. Hazard checks remain active. Actors on another floor use their route as doors already do. An unreachable actor overhead no longer ends a walk in a futile aim scan.

## Controls

Both probes loaded `L5_terra_01_t00192` and made five identical approach requests. Both ended at their decision limit with no campaign credit.

* `L5_stairs_01` returned five warnings and [did not reach the actor](before.png).
* `L5_stairs_02` returned three warnings, then [targeted Arvena](after.png) on turns 45 and 47. Health stayed at 100.

[Tests](../../../tests/test_play_passage.py) distinguish an immediate retry from a changed observation and exercise actors above the player without a route.

## Returning to the house after the hunt

At stage 55, `L5_terra_03` repeatedly crossed a broad 425-unit warning boundary, then switched from routed approaches to straight manual movement. This abandoned the saved leg. The camera [ended up against a wall](wall.png). In the master file both fire references use a spell cast on a player trigger. Neither script specifies a 425-unit damage radius.

For indoor paths the [hazard check](../../../src/vibqa/play/hazards.py) now considers the next three-dimensional path segment. The walker retains the early warning on a path toward a contact trigger. It also stops on approaching within 192 units, a heuristic margin independent of the path. The margin is not the actual trigger volume. The narrower handling requires a script with every cast inside an explicit player trigger and no distance condition. A crosshair hit, damage, other trap types and outdoor walks retain their checks. [Controls](../../../tests/test_play_world.py) cover a direct approach, side pass, elevation, drift, mixed scripts and crosshair contact.

All continuations started at `L5_terra_03_t00184` (`3e5743c2d6`).

* `L5_fire_01` issued four identical approach requests. Three stopped at the warning boundary. The fourth reached Arvena.
* `L5_fire_02` reached Arvena on the first request but still reported the fire on the floor below after exhausting the path nodes. Include the final leg to the target. `L5_fire_03` then reported arrival on the first request. The closest observed distances to the two fire references were 336 and 398 units.
* In `L5_terra_04` the model chose `go_to` first. One route and 156 frames later the character [targeted Arvena](returned.png) at 100 health. Dialogue advanced the contract to stage 60 and the next routed walk reached the basement door.
