# AI-131 · The persuasion wheel disappeared from the driver's controls

_Formerly H-325._

**Harness / QA Runner · fixed locally** in `v3.menu_of` and `skills.menu_select`. Build 135, `field_training`.

After `L5_terra_40` decision 374 selected Start, [the screen](stuck.png) showed the wheel and a disabled Done button. Only Bribe had a rectangular target with text. The model made 28 more decisions without completing the round. Gold went from 73 to 60. The session was stopped at 403 decisions.

The four slices share a zero-size image. Anchor them to the displayed disposition, scale to the menu canvas and check each slice's dimmer. When Done is disabled a model sees the remaining labels and score. Click only once per decision, including on Bribe. `tests/test_play_persuasion.py` checks geometry, incomplete telemetry and a no-change control.

Assisted diagnostic `QA_L5_wheel_01` used the same `_40_t02751` checkpoint. The first selection [darkened exactly one wedge](one.png), and the next two disabled the corresponding choices. After four selections [Done was enabled](done.png) and [returned to dialogue](dialogue.png). Gold stayed at 73 and disposition fell from 45 to 41. The check took 14 decisions in 87 seconds and cost $0. The scratch sandbox was removed. The model now has control over the round. It has no advance estimate of a person's preference or each wedge's effect.
