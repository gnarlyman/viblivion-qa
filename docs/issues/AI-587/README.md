# AI-587: The plan sent her home before the quest was done

**AI Play / rt-play** · fixed, seen in the game (`rt_life_07`) · seen in `rt_life_06`

Mazgra found Erthor, who would not leave before the last zombie was dead. She went home to report the rescue, was sent back, and did it again.

**Causes**

- What happened while a plan was being written was thrown away when the plan arrived. Erthor's words were lost that way.
- The planner never heard what people say.
- The quest guide knew why Erthor stays, but nobody had asked it.

**Fix**

- What happened meanwhile is kept for the next plan.
- What a person said goes with the result of the talk.
- Each plan request carries what the guide says about every open quest at its present stage (`quest_guide.brief`, up to 2,000 letters).

**Seen:** in `rt_life_07` she killed the last zombie at 60 s, told Erthor to follow at 82 s and handed him over at 190 s.

Tests: `tests/test_rt_play_life.py`, `tests/test_play_quest_guide.py`.
