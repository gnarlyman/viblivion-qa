# AI-90 · Cancelling Wait lost the observed time

_Formerly H-284._

**Harness / QA Runner. Fixed locally.** On build 135 `L5_terra_14` found a locked shop at midday. Decisions 105 through 115 alternated between opening Wait and cancelling. Its automatic recovery `20261216_020823_39b9` repeated the pattern at decisions 4 through 14. After Cancel the next request showed an option number and click outcome, with no [displayed time](clock.png).

The [menu reader](../../../src/vibqa/play/v3.py) identifies the displayed day and time on the Wait or Rest screen. After a Cancel click returns to gameplay, [selection](../../../src/vibqa/play/skills.py) reports `clock_before_cancel` in the action result. This historical reading stays in recent actions. It does not predict shop hours or indicate that the requested wait happened. [Tests](../../../tests/test_play_bed.py) reject hidden times, confirming a wait and returning to a different menu.

Replaying the archived clicks from physical turns 666 and 43 returned “Tirdas 12:06 pm” in both. On two matched pairs of offline Terra decisions, both original observations led to opening Wait. With the reading included one still opened Wait and one searched for the shopkeeper. Four calls took 17.9 seconds total, cost unavailable. The first probe stopped after its first control when the initial cursor required an extra sample. The recovery pair used its next complete click. Raw outputs are in `clock_c9937499b6` and `clock_a51eb8f9c9` under `E:\ViblivionQA\scratch_probes\field_training`. The tests verify delivery only. Consistent use by the driver remains open.
