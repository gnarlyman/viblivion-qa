**Class:** AI play / harness issue. Not a game issue.

## What happened

Veyra (`batch1_neutral_043` t130, build 393) swam to the fishing spot of Go Fish at full health and fought a Rumare Slaughterfish Brood Mother with 200 health (`attack FF00318A guarded`). She drowned in the middle of the duel.

| | Breath left | Her health | Fish |
| --- | --- | --- | --- |
| start, at the surface | 34 s | 348 | 200 |
| | 20.7 s | 324 | 104 |
| | 10.8 s | 280 | 104 |
| | 2.9 s | 268 | 35 |
| world frame 79251 | **0** | 239 | 21 |
| world frame 79468, 3.6 s later | 0 | **0** | 21 |

The fish cost her about 110 health in 45 seconds. The missing air took the other 239 in under four seconds. She kept swinging, and was healed twice in between, until she was dead.

She fought at a height of about -250. At the start of the same fight she had her head out of the water at -94 to -113, so the air was roughly 145 units above her.

## Cause

`src/vibqa/play/duel.py` does not look at the breath at all: the word does not occur in the file. The older fight loop ends with `low_breath` (`skills.py:3859`, `breath.ends(session, obs, LOW_BREATH_PCT - 10)`), and so do walks and trips. The decision model was not asked again before she was dead.

The result does not say it either: "You are losing this fight: you lost 348 HP while the Rumare Slaughterfish Brood Mother lost 89% of its health." The planner learns that the fish is too strong, not that she ran out of air. The career keeps the loss as a death near a foe.

## Possible fix (not tried)

- In the duel, go up for air when it runs low, and go on fighting at the surface. End with `low_breath` when that is not possible.
- Say "you drowned" in the result, and in the loss that the career remembers.

## Evidence

`E:\ViblivionQA\ai_sessions\batch1_neutral_043`: `events.jsonl` turns 129 and 130, `turns.jsonl` (`body.breath`), `duel_trace.jsonl`.

Related: AI-493, AI-779, AI-637.
