# AI-68 · Losing a guide at a city gate

_Formerly H-258._

**Harness / QA Runner. Fixed locally on build 135.**

In `L5_terra_01`, the hunt reached stage 50. At turn 1102 the last observation of living Pinarus put him close to a single linked door in Anvil. At turn 1110 Terra reached [that gate](anvil.png) but remained inside the city. The game displayed “The Gold Coast” while the atlas estimated “Door to Whitmond” and returned an unnamed exterior cell ID. The driver kept looking in town and returned to the hunter's empty house.

[World data](../../../src/vibqa/play/world.py) now distinguishes Tamriel from separate exterior spaces and interiors. [Vision](../../../src/vibqa/play/vision.py) describes the current area and linked destinations even without a place name. An empty search for an actor can report a recent living sighting by a single linked door in the current space. That is a lead. It cannot prove passage or current status. The HUD is preserved independently because other messages, including notices and speech, can appear there. Door region estimates can still differ from the game's caption.

* Replaying the recorded observations through turn 1111 identifies the last sighting at turn 1102 by `00006B98` and reports that it leads to open country. [Tests](../../../tests/test_play_vision.py) cover absent and ambiguous evidence. [World tests](../../../tests/test_play_world.py) check area types.
* In `L5_terra_02`, resumed from `L5_terra_01_t00992`, turn 120 activated the door and changed cells. By turn 124 Terra [rejoined Pinarus](coast.png) in Tamriel. It followed him to the lions. This is one successful continuation. The driver had more than one source of information about that gate.
