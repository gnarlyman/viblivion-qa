# {ID}: Somebody heard out counts as heard out again after exactly a day of waiting

**Domain:** AI Play / rt-play. Not a game bug. Found in the review of the planner's reports on 2026-12-28.

`batch1_knight_098`, decisions 222 to 225: asked Sinderion at 11:14, waited until 12:20 the next day for the elixir, and the next `ask` was still held back.

`src/vibqa/rt_play/pilot.py:998` compares hours of the day: `(hour - then) % 24 >= SAME_TALK` (3 hours). 25 hours later gives 1. Every wait of 24 to 27 hours is hit, and that is what people in quests ask for ("come back tomorrow").

Next: compare with the day as well (days passed or the total game hours).
