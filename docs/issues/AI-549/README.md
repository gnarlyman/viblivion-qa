# AI-549: The decision model was asked far too often, and nobody could see how often

**AI Play / `rt-play`** · fixed in code and tests, not yet seen in a run

The user saw 2.8 million tokens on the decision model after one day. No page showed that number, and nothing kept it.

**Counting.** Every call to the decision model is now one line in `ai_sessions/_usage/decision_calls.jsonl`: when, which session, what for, tokens,
price and time. The calls from before were added from the session records. Up to run 7 that is 1,468 calls, 2,821,219 tokens and $0.28:

| What for | Calls | Tokens |
|---|---|---|
| Choosing the next move | 551 | 1,227,176 |
| My own tests of prompts and models | 596 | 1,026,000 |
| The old mode without quests (`soak_explore`) | 259 | 483,599 |
| Looking at the picture for faults | 62 | 84,444 |

The **AI Sessions** page shows it: a table for all sessions, for today and by purpose, and per session the calls, calls a minute, tokens and price.

**Asking less.** In `rt_shara_06`, 125 of 237 questions had only one sensible answer: 61 times the next step of the plan, 64 times "stand by, the plan is
coming". Those are no longer asked. A question is asked when there is something to decide: an enemy, low health, somebody new to talk to, something
new to take, or a step that did not work.

**Shorter questions.** A question had 2,188 tokens on average and now has 1,368. The long goal text is gone from it, because Sonnet says in one line who
she is. 45 recorded questions were asked again in the short form: 36 got the same answer, and most of the other 9 were as good or better.

**The picture** went to the model every 10 seconds. Now a check on this computer looks for the colors of a fault, and the model is asked once a minute, or
when that check finds something.

Together that should bring a run like `rt_shara_06` from 580,000 tokens to about 165,000. That is an estimate from its record.

Tests: `tests/test_rt_play_life.py`, `tests/test_ai_web.py`.
