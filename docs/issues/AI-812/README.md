**Class:** AI play / harness issue. Not a game issue.

## What happened

Urzara (`batch1_knight_039`, build 393) stood at Dragonclaw Rock in the quest Lifting the Vale. Her plan was to go on to the next landmark, The Sentinel.

| Turn | |
| --- | --- |
| 473 | `survey "The Sentinel"`: one match, the book **Night Falls on Sentinel** in Goblin Jim's Cave. The answer carried the hint "Only mapped items in other areas matched." |
| 474 | Offered as "Travel to Night Falls on Sentinel in Goblin Jim's Cave, 8629 m away: found when she looked for "The Sentinel"". The decision model took it, 0.374 against 0.317 for going on with the quest. She took the map to Bleak Flats Cave. |
| 475-476 | `onward` searched again and walked on toward the book. |
| 477 | A Clannfear met her there and killed her (AI-811 is why she lost that fight). |

## The same place, done right

Her retry (`batch1_knight_040`, from the save at Dragonclaw Rock) made the same survey and got the same single match. The planner wrote "not the unrelated book Night Falls on Sentinel", and she took "Go on with the quest" instead. Two decisions later the journal said she had reached The Sentinel. So the quest entry knew the way.

## Cause

`src/vibqa/rt_play/moves.py`, `_world`: every survey hit becomes a move, "Travel to ...: found when she looked for ...". The move does not say that the hit is a book, nor that its name is not the one she asked for. The hint about it is in the survey's answer, not in the move.

The rule already exists for two neighbouring cases:

- AI-313: a `path to X` survey skips items not named exactly.
- AI-584: when the one she named is shut off, nothing else of that name will do (it was a book there too).

Neither covers a plain survey for a landmark that the survey does not know.

## Possible fix (not tried)

When `vision.remote_item_matches` holds and no hit has the name she asked for, say in the move what the thing is ("the book ..., not The Sentinel"), or do not offer the trip while a quest entry leads on.

## Evidence

`E:\ViblivionQA\ai_sessions\batch1_knight_039`: `events.jsonl` turns 473-477, `situation\choices.jsonl` turn 474. `batch1_knight_040`: `events.jsonl` turns 3-7. Seen once.

Related: AI-313, AI-584, AI-811.
