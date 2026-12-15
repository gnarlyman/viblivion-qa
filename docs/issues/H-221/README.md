# H-221 — Injury advice reports no danger during repeated health loss

**Open. Harness / QA Runner and Scripts.** Build 135 (`5a9f1a0`), Sonnet 5.5, [timed v4 tutorial runs](../H-218/README.md#v4-live-checks). The injury observation uses only the current distance to living hostiles. The 450-unit proximity test in [the session](../../../src/vibqa/play/session.py) can report `in_danger=false` and prioritize healing through consecutive losses of health. The source of each hit and the effect of the advice on the driver's choices remain unverified. No game defect is claimed.

| Fresh start | Evidence in the Natural Caverns |
| --- | --- |
| `NG_v4_01` | Turns 132 and 133 waited five seconds each. HP fell from 33.9 to 28.9 to 7.9. A heal ended at 4.9. At decision 136 the model saw a living hostile Goblin Witch 989 units away, `in_danger=false`, and no active effects on its last query. It waited two seconds and died. |
| `NG_v4_03` | A heal and three retreats reduced the observed HP from 24 to 1 on turns 119–122. All four decisions had `in_danger=false`. The witch was hostile for those decisions. On decision 123 the hostile flag had cleared. A five-second wait ended at the Load screen. The last sampled HP was still positive. |

| [Run 01, turn 136](caverns.png) | [Run 03, turn 123](load.png) |
| --- | --- |
| ![Death after waiting](caverns.png) | ![Load screen after waiting](load.png) |

Check the model records in each session's `turns.jsonl`. Compare `model_obs.injury`, `nearby`, `action` and the raw before and after health fields. As a control, `NG_v4_02` turn 173 had three living hostiles within 226 units and reported danger correctly. A future check should distinguish recent damage from proximity and test both a continuing threat at range and a safe interval after combat.
