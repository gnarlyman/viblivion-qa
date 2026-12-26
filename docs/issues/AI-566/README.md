# AI-566: Plans were out of date when they came

**AI Play / `rt-play`** · fixed in code and tests

Sonnet writes a plan in 6 to 12 seconds, and she plays on meanwhile. The new plan then replaced the old one as it stood. In `rt_shara_09`:

- She had slept and taken her level. The next two plans sent her to bed again.
- She flew from Chorrol to Cloud Ruler Temple while a plan was being written. It began with Modryn Oreyn in Chorrol, so she flew back without seeing Jauffre.
- She had asked the Countess of Chorrol for aid, and was sent to her once more.
- A plan written while she spoke with Jauffre began with "ask" and "ask Martin". By then she had asked both. She left the hall, came in again and left once
  more.

What changed:

- **Steps done meanwhile count as done.** When she has used the map since the plan was asked for, the steps before that flight are dropped too, and the planner
  is told which ones. "Ask" without a name goes on with the talk she was in, and is done when that talk is over.
- **A plan is taken over between two moves.** It used to replace the old one in the middle of a walk. The walk then belonged to no plan, and its step came again.
- **Going to bed for a level** is a step only while a level is waiting. For other reasons, such as a quest or her health, it stays one.
- **"The plan is old"** now means 15 decisions without a step done. It used to mean 15 decisions, which cost a new plan while everything went well.

Tests: `tests/test_rt_play_life.py`.
