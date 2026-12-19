# AI-12 Walking after a fight kept the camera pointed at the floor

_Formerly H-201._

**Harness / QA Runner. Fixed locally on build 135, game revision 5a9f1a0.**

In `NG_guide_04`, aiming at a rat left the view tilted roughly 51° down during the following walk. An observer could see the ground even as the driver navigated by coordinates.

![Floor during a walk in the control](before.png)

Walking now corrects pitch with ordinary mouse input. Preserve heading, swimming and deliberate aim at a nearby object. In `NG_reference_01`, the first walk at frame 15 took pitch from 50.5° down to 0°. Frame 28 repeated that from 52.3°. The result below is another walk in the same interior, not a synchronized image comparison.

![Level view on the way to a chest](after.png)

`test_play_vision.py` checks positive and negative pitch, small errors, swimming, menus and direct movement. This changes the harness camera policy. No game rendering defect is claimed.
