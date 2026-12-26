# AI-526: `rt-play` could not follow the goal `own_life`

**AI Play / rt-play planning** · fixed, checked in the game

The goal tells the player to use `consult journal` and `readiness`, and `rt-play` had neither. Its planner saw the cell, the position, the
HUD and the number of visited cells, the decision model little more. In `rt_20261225_163017_d47805` Sonnet asked for the journal in all
three plans, and the decisions were nearly all "continue straight ahead" or "veer".

Fixed: with a character, `rt-play` is now an ordinary play session with everything `situation-v1` knows, and only the question to the model
is different. A fast decision model picks from a list of ready actions while the game runs on. Sonnet plans in the background, and its
steps join the list. How it works: [Play without pauses](../../AI_PLAY_MODELS.md#play-without-pauses-rt-play).

From the same save (`shara_after_069_t05460`):

| | `situation-v1`, `shara_after_070` | `rt-play`, `rt_shara_05` |
|---|---|---|
| Real time | 514 s, then stopped by hand | 901 s, 151 of them for the start |
| Time in the game | 51 s | 807 s |
| Decisions | 59 | 89 |
| Quests advanced | none | 2 |
| Other gains | 1 item | 2 kills, 1 skill point, 1 place, 155 gold, 5 items |
| Waiting for a model with the game stopped | nearly all of it | none |

One run each, so this shows that it works and not how much better it is.

A longer pair, both from `shara_after_068_t03131`:

| | `situation-v1`, `shara_after_069` | `rt-play`, `rt_shara_06` | `rt-play`, `rt_shara_08`, after AI-546 to AI-551 |
|---|---|---|---|
| Real time | 3,086 s | 3,001 s | 2,732 s |
| Time in the game | 2,094 s | 3,243 s | 2,744 s |
| Quests | 1 completed, 2 advanced | 4 advanced | 1 completed, 2 advanced |
| Level and skills | 9 skill points | 1 level, 10 skill points | 13 skill points |
| Kills | 13 | 11 | 42 |
| Gold | 194 less | 432 more | 123 more |
| Cost of the models | $4.70 | $1.77 | $1.70 |
| How it ended | stopped | time was up | she fell to her death at the Sigil Stone (AI-563) |

`rt-play` gets at least as much done, at a third of the cost. The death in `rt_shara_08` came from the route, which both ways to play share. `rt_shara_09` started from
the last save before it, with that fixed, and closed the gate.

How it went on, an hour of play each. The planner is a different model since the evening of 2026-12-25, and it reports no price:

| | `rt_shara_21` | `rt_life_29` | `rt_life_47` | `rt_shara_53` | `rt_life_49` |
|---|---|---|---|---|---|
| Real time | 3,601 s | 3,552 s | 3,601 s | 3,602 s | 3,602 s |
| Quests completed | 2 | | 1 | 2 | 5 |
| Quests advanced | 3 | | 3 | 1 | 1 |
| Skill points | 22 | | 12 | 14, and 1 level | 9, and 1 level |
| Kills | | | 15 | 52 | 23 |
| Decisions | | 436 | 365 | 465 | 448 |
| Plans | | | 62 | 65 | 50 |
| Tokens read by the models | | 1,410,000 | 966,000 | 1,149,000 | 698,000 |

Empty fields were not written down. These are different saves and two characters, so the numbers show a direction and no exact gain. The main quest was
completed in `rt_life_47`.

Tests: `tests/test_rt_play_life.py`.
