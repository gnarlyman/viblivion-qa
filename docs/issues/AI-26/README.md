# AI-26 A repeated instruction can hide a stalled scene

_Formerly H-215._

**Harness / QA Runner and Scripts, AI play. Fixed locally with offline trace verification on build 135.** The new detector has yet to drive a live recovery. The batch that exposed this problem kept the original runner for its entire duration.

## Observed behavior

`NG_crumb_03` followed the suggestion to make room at the cell gate. The first retreat on turn 17 stopped early. A second on turn 19 moved less than a unit. The same order kept playing. Tiny shifts altered the reported actor distances, speech kept interrupting the silence check and the model alternated between moving, looking, waiting, listening and consulting the guide. The original detector missed this combination.

![Turn 19 with a repeated instruction and the gate still closed](repeated-order.png)

After changing its angle and moving on turn 139, the character could finally retreat far enough on turn 143. Dialogue opened on turn 144. `NG_crumb_02` had escaped the same problem with a lateral move, backing up and a final retreat before dialogue on turn 91. All turn numbers are zero-based. The successful late attempts leave the earlier ineffective actions visible in the [batch review](../AI-25/README.md).

![Turn 144 when the conversation actually opened](audience.png)

## Bounded detection

`Progress` checks recent decisions in the same area and step. It requires the same line on at least one in four decisions, a movement attempt, no active menu, no visible live threat, unchanged health and actor identities, and less than 48 units of variation from the latest player position and actor distances. A new line, including a second line in the same observation, breaks the match. The check knows no character, location, quest, dialogue text or coordinates.

Twelve qualifying decisions raise an alert that suggests sidestepping an obstruction. Twenty-four signal a stall to the existing recovery policy. This trades some chances of eventual unaided success for a bounded retry from a previous save within the original budget. It does not prove a game defect.

## Verification

The new regression test failed on the original detector. Replay the stored turns with `check_stalls.py` in this folder. The first warning and first stall would occur on turns 35 and 47 for `NG_crumb_02` and 28 and 40 for `NG_crumb_03`. The new condition stays quiet for `NG_full_03`, the four `NG_open_0*` trials and the quick opening in `NG_crumb_01`. Replaying a trace cannot establish how the model will respond to the warning.

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_play_progress.py
.\.venv\Scripts\python.exe docs\issues\AI-26\check_stalls.py E:\ViblivionQA\ai_sessions
```
