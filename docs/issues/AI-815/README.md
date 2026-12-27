**Class:** AI play / harness issue. Not a game issue.

## What happened

Urzara (`batch1_knight_041` t164, build 393) walked to the Element of Perception in the Test of Perception (`000704D3`) at full health and was dead about eight seconds later. There was no enemy.

The rockfall `0007137E` hangs over the walkway. When it began to move she stopped to wait, as AI-638 taught her, but **under it**:

| World frame | Her place | Distance to the heap's middle | Health |
| --- | --- | --- | --- |
| 78214 | walking | 225 | 308 |
| 78221 | told to wait | 188 | 308 |
| 78235-78289 | standing still (5908, 1500) | 153 to 146 | 308 |
| 78295 | hit | 172 | 272 |
| 78319-78349 | standing still again (5886, 1415) | 259 to 270 | 272 |
| 78355 | hit again, pushed off the walkway | 276 | 254 |
| 78387 | about 110 units below the walkway | - | 0 |

The heap's radius (`rad`) was 247.5 while it hung there and 355 to 586 as the rocks spread, so she stood inside of it the whole time.

## Cause

`src/vibqa/play/swings.py`, `_coming`: she waits when the heap is more than `TOO_NEAR` = 100 units along her way, and runs on when it is nearer. The size of the heap is not asked, though the game reports it at each step.

After the first hit the same rule kept her standing where the rocks were still rolling.

AI-638 passed this place in `rt_shara_35`, where she stopped far enough away. Its note says that the heap starts when she is about 220 units away, which is already inside its radius.

## Possible fix (not tried)

Compare with the heap's radius. When she is under it as it begins to move, going back along the way she came (or running through) beats standing still. Do not wait where the rocks are still spreading.

## Evidence

`E:\ViblivionQA\ai_sessions\batch1_knight_041`: `turns.jsonl` (last 40 steps), frames `t2016` to `t2021`: boulders on the walkway beside her. The planner of the next session (`batch1_knight_042` t0) chose another trial "rather than repeating the fatal Perception route".

Related: AI-638, AI-521, AI-635.
