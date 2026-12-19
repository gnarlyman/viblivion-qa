# ~~AI-38 A dialogue fade could end play before the handoff checkpoint~~

_Formerly H-228._

**Harness / QA Runner, fixed on build 135 (`5a9f1a0`).** Terra delivered the Amulet of Kings in Weynon House in `MQ02_terra_02`. The game removed it from inventory and Jauffre told the character where to find Martin. Physical turn 184 already showed Deliver the Amulet at stage 100 and Find the Heir at stage 10. After Goodbye the first gameplay sample still had `fade_lock=1`. The driver declared completion at the next decision. The original verdict remains failed because no settled gameplay sample was recorded and no handoff checkpoint was saved.

The [session loop](../../../src/vibqa/play/session.py) now allows up to ten 100 ms waits after closing a menu on a continuation branch. Each wait is logged. The loop stops when the fade clears, control passes to another menu, or health reaches zero. A new notification goes back to the driver. The [judge](../../../src/vibqa/play/judge.py) still requires a living player back in gameplay for a gate marked `in_game`. A completed goal requests a checkpoint immediately under the ordinary quiet-save checks. Mid-scene dialogue checkpoints keep their distance requirement.

## Retest

The focused retest `MQ02_terra_03` resumed at `MQ02_terra_02_t00069` just inside Weynon House. Terra found Jauffre and repeated the conversation in 12 decisions. The Amulet count fell from one to zero. Turn 115 confirmed both quest changes. The fade was still active after Goodbye at turn 117. One wait at turn 118 produced a stable sample at 100 HP. Turn 119 created `MQ02_terra_03_t00119`. The checkpoint's SHA-256 and lineage back to New Game verified without assistance.

| Original final sample | Retest during dialogue | Retest after checkpoint |
| --- | --- | --- |
| [Fade still active](fade.png) | [Quest updated](dialogue.png) | [Find the Heir added](success.png) |

Replaying the recorded journal through turn 117 with the current judge leaves only the delivery gate satisfied. Replaying through the settled gameplay sample passes. A model's completion claim alone cannot make that difference.

## Full trip from City Isle

`MQ02_terra_04` passed on build 135 in 25 decisions and 173.9 seconds. Terra resumed `MQ02_terra_01_t00131` within 0.212 units of the recorded position, with one Amulet, MQ02 at stage 20 and MQ03 at stage 0. It used [ordinary fast travel](../AI-37/README.md), opened Weynon House and targeted living Jauffre (`0001CB98`) on turn 103. It [offered the Amulet](give.png) and [Jauffre recognized it](received.png). The first observed count of zero was turn 117. Turn 189 recorded MQ02 stage 100 and MQ03 stage 10. A replay ending at turn 191 fails the last gate. Turn 192 recorded live gameplay at 100 HP, and turn 193 saved [the start of Find the Heir](find-the-heir.png).

The four verified nodes in order are `MQ02_terra_04_t00006` (map arrival), `MQ02_terra_04_t00035` (Weynon Priory quest stage), `MQ02_terra_04_t00072` (inside the house) and `MQ02_terra_04_t00193` (quest handoff). The last save has SHA-256 `cc23dea990ee485f8a2d207f224610ceab93b9f68a438cb0fa7163ceebf55f1d`. There were no recoveries, human turns, compass observations, screenshot requests, marker actions or watch faults. This is one complete Viblivion branch from City Isle. No Retail comparison was performed for this trip.

[Continuation tests](../../../tests/test_play_continuation.py) reject an already finished save, a retained Amulet, missing stages, death and an active fade. They also cover interrupted, blocked and completed waits. [Lineage tests](../../../tests/test_play_checkpoint_lineage.py) reject forged roots, mismatched sessions, marker input and invalid provenance.
