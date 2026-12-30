# Standing still under fire: a choice is thrown away at every hit, and a trap ends the flight

**Class:** AI Play issue (harness), no game bug.

## What happened
`batch1_good_147`, Fort Bulwark (cell `01000FD6`), 2026-12-30 03:00:24 to 03:01:14, records t3465 to t3492. Elara, 479 health, against two Conjurers, a Spider Daedra and a Frost Atronach. They died with full magicka.

| Records | What | Health |
| --- | --- | --- |
| t3466-3469 | stands for 229 frames (3.8 s) while a move is chosen | 395 -> 209 |
| t3471 | `evade` ends after one step: `hazard_near` (dart trap `010010BD`) | 209 |
| t3478 | `evade` ends after four steps: `hazard_near` (dart trap `01000FE3`) | 209 |
| t3479-3482 | stands for 229 frames (3.8 s) | 209 -> 21 |
| t3490 | two potions | 21 -> 121 |
| t3491 | dead | 0 |

## Causes
1. `rt_play/pilot.startled` calls an answer off when a hit costs more than 6 % of full health, up to three times in a row. In a fight every hit does that. The answer takes 0.15 to 0.2 s, asking again 0.7 to 1.5 s (`situation/overtaken.jsonl`: "she was hit" five times around these two questions).
2. `trip.past` lets a trap warning end any walk with an enemy near. In a flight that means to stop beside the trap with the enemies behind.
3. Between two moves the game runs for 75 to 150 frames (median per session) before the question is even asked. The observation is built twice. Being measured.
