# AI-667: Pushed at the open wing of a gate while an archer shot at her

**AI Play / Walking** · fixed in code and tests · found on 2026-12-26 in `rt_life_28`

In Sel Vanua (Miscarcand) Mazgra followed a Skeleton Hero past the open gate `00024672` and ended up in the pocket between its wing and the wall. The gate was open, so she never used it. She pushed at the wing in a chase, a step forward and a walk into cover, about 20 seconds in all, and then left the ruin. The Hero stood 560 units away with a bow.

[AI-444](../AI-444/README.md) shuts a door whose leaf is in the way. It did not help here for two reasons:

- It works out the leaf from the hinge and the drawn middle. This gate has two wings, and the game gives the middle of both.
- It did nothing with an enemy within 450 units, or with one that ends a trip.

**Fix:** when a walk gets nowhere and the crosshair is on an open door, that door is what holds her up, and she shuts it. Only an enemy within striking reach keeps her from it. The gate is opened again when it is in the way shut.

In 98 recorded sessions characters pushed at open doors for 45 seconds, so this is rare.

Test: `tests/test_play_passage.py` (`test_the_wing_of_a_gate_that_holds_her_up_is_shut`).
