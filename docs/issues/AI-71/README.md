# AI-71 · A walk to a person brought up the lockpicking menu

_Formerly H-262._

**Harness / QA Runner. Fixed locally on build 135.**

In the Fighters Guild Dining Hall, `L5_terra_05` could sense Azzan at a horizontal distance of 61. A [locked door](door.png) was under the crosshair. The model received “Very Easy” but the walker only recognized requirements for a key. Turn 481 delivered an automatic local door activation inside a walk to Azzan, opening the [lockpicking menu](lock.png). Terra closed it and eventually chose to wait until morning.

[Door observations and the walker](../../../src/vibqa/play/protocol.py) now share the prompt set. [Approach and aim](../../../src/vibqa/play/skills.py) can report `locked_door` for an intervening rated door. The driver can still deliberately approach the door itself. A prior lock message does not prevent an approach once the current prompt is gone.

`L5_offhours_01` loaded `L5_terra_05_t00378`, searched for the living actor and approached twice. Both walks stopped at [door 0004F8FB](stopped.png) and neither opened a menu. [Tests](../../../tests/test_play_vision.py) cover all difficulty labels, hard key requirements, an absent prompt and a different target type.
