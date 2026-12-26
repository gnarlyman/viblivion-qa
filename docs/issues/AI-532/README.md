# AI-532: The goals were worked out again after every step

**AI Play / Harness speed** · fixed in code and tests

Each step of a walk took 0.32 seconds of harness work beside 0.18 seconds of game. In real time she walks on meanwhile, so she steered
only twice a second. A profile of `rt_shara_03` put 73% of that work into the goals for the web page. For each quest in the game the
whole journal was read again, and every entry was compared with the names of all things.

Fixed: the goals on the page are worked out once for each decision and every 10 seconds, the journal is read once, and what an entry
names is remembered.

Test: `test_the_goals_on_the_page_are_worked_out_once_for_a_long_walk`.
