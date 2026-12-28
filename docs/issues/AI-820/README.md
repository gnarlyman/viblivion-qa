**Class:** AI play / harness issue. Not a game issue.

## What happened

Elara (`batch1_good_043`, build 393), quest A Brotherhood Betrayed. Carius Runellius (`0003843D`) wants to see Gelebourne's Journal.

| Turn | Game time | What she did |
| --- | --- | --- |
| 477 to 480 | 15:31 | Asks Carius. "I have no proof with me." She is told what he wants |
| 488 | 15:53 | Takes the journal in Raynil's room |
| 496 | 16:05 | Walks up to Carius, says nothing, and goes on to the inn |
| 503 to 511 | 17:32 | Waits at the inn, walks back to Carius, says nothing |
| 513, 514 | 19:37 | Walks up to him once more, says nothing, waits two hours beside him |
| 519 to 527 | 20:07 | Inn, chapel, and back |
| 532, 533 | after 20:08 | Asks him at last. "I have Gelebourne's journal." |

Three arrivals without a word, 43 decisions and about two and a half minutes of real time. The plans of that time wait for an investigation that nobody had asked him for.

## Cause

`onward._to_ask` decides whether she speaks to the person she has come to. Somebody asked less than `AGAIN` (3 game hours) ago is left alone, unless `talk.has_news` says yes. `has_news` looks only at whether a quest has moved on since the last talk.

Taking the journal moves no quest: that had happened earlier, when she read it in place (turn 465). So to `_to_ask` nothing was new, although the talk itself knows better: `talk` had marked the topic with "They have another answer for whoever carries Gelebourne's Journal". When the three hours were over, she asked.

[AI-456](../AI-456/README.md) solved the part before this: she now learns which thing is missing, and fetches it.

## Possible fix (not tried)

Remember for each person which thing they asked to see (the `needs_item` of the talk). When that thing is in the pack, `has_news` is true for them. This holds for every quest where somebody waits for a thing, not only for this one.

## Evidence

`E:\ViblivionQA\ai_sessions\batch1_good_043\events.jsonl`, turns 463 to 533.

**Code:** `src/vibqa/play/onward.py` (`_to_ask`, `AGAIN`), `src/vibqa/play/talk.py` (`has_news`).
**Related:** AI-456, AI-565, AI-607, AI-808.
