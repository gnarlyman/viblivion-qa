# H-208 An outdoor quest notification interrupted the exit check

**Harness / QA Runner. Build 135, game revision 5a9f1a0.** Preserve the first outdoor crossing and distinguish it from a verified run.

## First outdoor crossing

The model-only save lineage ran from `NG_guide_01` through `NG_guide_04`, `NG_reference_01`, `NG_reference_02`, `NG_reference_03` and `NG_reference_05`. A human selected restart points between sessions during development. No external or mock actions were part of the saved lineage. [H-206](../H-206/README.md) documents the grate into the Sewers. [H-207](../H-207/README.md) documents the unnecessary wall detour.

In `NG_reference_05`, turn 33 reached the Gate to City Isle. Sonnet activated it on turn 34, selected Finished on turn 35, and activated the gate again on turn 36. Physical turn 489 changed from interior `000272F2` to exterior `00005E3D` at 80 HP. The next sample opened a Repairing the Orrery notification. The remaining passive waits stayed in the menu.

![Target before the exit](exit.png)

![Confirmation choices](confirm.png)

![City Isle behind the notification, frame 471](notice.png)

The first crossing is **unverified** under the sustained-play requirement. The old check lost the activation. Running the corrected judge on the unchanged records retains turn 489 and identifies a pending notification, with zero consecutive valid gameplay samples after the interruption. No credit was added to the old result.

## Verification rule

When a listed notification interrupts a new exterior arrival, give the driver its ordinary menu turn. Require a physical click linked to a model menu selection and a fresh sequence of ten valid, live exterior samples. A different cell, death, unrelated menu, missing click, discontinuity or nine samples cannot pass. `tests/test_play_exit_transition.py` checks these controls. Menu IDs and the expected transition are private goal data.
