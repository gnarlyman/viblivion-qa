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
