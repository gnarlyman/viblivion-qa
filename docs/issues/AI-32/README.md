# ~~AI-32 — Injury advice reports no danger during repeated health loss~~

_Formerly H-221._

**Harness / QA Runner and Scripts. Advisory verified against archived captures.** Build 135 (`5a9f1a0`), Sonnet 5.5, [timed v4 tutorial runs](../AI-29/README.md#v4-live-checks). The original injury observation used a 450-unit proximity test that reported `in_danger=false` while the player was losing health. The source of each hit and the effect of the advice on the driver's choices remain unverified.

| Fresh start | Evidence in the Natural Caverns |
| --- | --- |
| `NG_v4_01` | Turns 132 and 133 waited five seconds each. HP fell from 33.9 to 28.9 to 7.9. A heal ended at 4.9. At decision 136 the model saw a living hostile Goblin Witch 989 units away, `in_danger=false`, and no active effects on its last query. It waited two seconds and died. |
| `NG_v4_03` | A heal and three retreats reduced the observed HP from 24 to 1 on turns 119–122. All four decisions had `in_danger=false`. The witch was hostile for those decisions. On decision 123 the hostile flag had cleared. A five-second wait ended at the Load screen. The last sampled HP was still positive. |

| [Run 01, turn 136](caverns.png) | [Run 03, turn 123](load.png) |
| --- | --- |
| ![Death after waiting](caverns.png) | ![Load screen after waiting](load.png) |

The [advisory](../../../src/vibqa/play/danger.py) keeps the proximity check and adds observed HP drops from the previous eight seconds of gameplay. It uses the raw before and after observations from physical turns, skips model summaries of the same turns, and stops at a cell transition or an observed kill that clears the known hostiles. After four damage-free gameplay seconds, older damage alone no longer signals danger. The advice still allows healing during danger.

I re-evaluated each decision using physical observations available before it in the archived `turns.jsonl`.

| Archived session | Decision | Health | Nearest flagged hostile | Previous advice | Revised advice |
| --- | --- | --- | --- | --- | --- |
| `NG_v4_01` | 136 | 4.9 HP | 989 units | Heal before advancing | In danger, 29.0 HP lost recently |
| `NG_v4_03` | 123 | 1.0 HP | None | Heal before advancing | In danger, 31.0 HP lost recently |
| `NG_v4_02` | 173 | 4.3 HP | 46 units | In danger | In danger |

At decision 94 in `NG_v4_02`, the advisory reported danger and 10.0 HP of recent loss before combat finished. It cleared the warning after the observed kill. The [tests](../../../tests/test_play_danger.py) also cover a quiet interval, damage after a kill, and a healing gain between hits.

**Fixed locally on build 135.** In [MQ03_terra_02](../AI-39/README.md), turn 296, travel yielded at 94 HP. The nearest hostile was 776 units away, outside the old 450-unit threshold. The driver received `in_danger=true` and `recent_damage_hp=6`. At turn 388 it had killed the opponent, healed to 41 HP and received a clear advisory. This checks the signal. Further runs are needed to measure survival rates.
