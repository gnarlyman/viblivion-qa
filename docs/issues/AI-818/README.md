**Class:** AI play / harness issue. Not a game issue.

## What happened

Veyra (`batch1_neutral_044`, build 393) was in The Painted World, with repair hammers in the pack.

| Turn | What happened | Worst condition she was shown |
| --- | --- | --- |
| 107 | Three-minute fight with a Painted Troll: 50 swings, 44 blows taken, 17 blocked | ok |
| 108 | Troll dead, no enemy near. Decided 00:13:30 UTC to walk on | still ok, and no repair among the choices |
| (save) | Checkpoint `batch1_neutral_044_t05587`, 00:13:31 UTC | |
| 109 | On to the Bosmer Thief, stopped by the next troll | **23%** (the limit is 85%) |
| 110 | Fights the next troll, 1,371 units away | 23% |

Turn 108 was her one quiet moment. The save that showed the damage came one second after she had decided.

## Cause

The wear of worn gear is known only from saves. `session.saved_wear` is set when a session starts from a node and after each committed checkpoint (`play/session.py`, about lines 784 and 1781). `readiness._condition` and `field_repair.worst` read nothing else, and `preparation.py` offers `repair` only when that figure is below the limit.

A fight does not make the figure doubtful. Until the next save, gear that was whole before a fight counts as whole after it. `field_repair.mended` corrects the figure after a repair; nothing does so after blows.

## Possible fix (not tried)

After a fight with many blows taken, blocked or landed, either save before the next decision when no enemy is near, or treat the wear as unknown and offer the repair. The Repair menu shows the true condition when it opens, so a needless visit costs little. AI-556 is the opposite fault (clicking through the pack for nothing) and must not come back.

## Not known

- How often this happens. This is one case, read from one session.
- Whether mended gear would have changed the next fight. It was still running when this was written.

## Evidence

`E:\ViblivionQA\ai_sessions\batch1_neutral_044`: `events.jsonl` turns 107 to 110, `situation\choices.jsonl` turn 108 (scored choices `plan_1`, `found_0`, `loot_Painted_Troll`, `activate_target`, `plan_2`), and `_nodes\batch1_neutral_044_t05587\node.json` (`created_at`).

Related: AI-375, AI-535, AI-556.

## Later in the same session: she was told, and still did not repair

She killed the second troll at turn 110. The save at 00:16:58 UTC shows the Dwarven Helmet at 0 of 400 and the Orcish Gauntlets at 122 of 600. The sword was not broken.

At turn 111 nobody was near, her card said `condition 0%/85%`, and the repair was among the choices:

| Choice | Score |
| --- | --- |
| `plan_1` (travel to the Bosmer Thief) | 0.427 |
| `prepare_repair` | 0.232 |
| `loot_Painted_Troll` | 0.173 |

She walked on, met the third troll at turn 113 ("hopeless", 348 to 187 health), and died at 00:20 UTC. The plan was made at turn 105, when the wear was not known, and had no repair step. Nothing made it again when the helmet broke.

So there are two gaps: the late reading (turn 108), and a known break that does not outrank a plan step when nobody is near (turn 111). The second is the worse one. Whether whole armor would have saved her is not known.

Possible fix for the second (not tried): with a worn piece broken, hammers in the pack and no enemy near, repair before the next plan step, or have the plan made again.

## Confirmed in live play (2026-12-27)

`batch1_good_045` turn 17 (build 397): "something she wears is at 15%, and nobody is near: mended before she goes on". Four pieces were repaired in one action: Steel War Axe from 15%, Orcish Helmet from 77%, Dwarven Greaves from 81%, Orcish Boots from 82%. No crash and no repeat.
