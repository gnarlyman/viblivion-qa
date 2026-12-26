# AI-766: The planner orders `gather` in dungeons where nothing can be gathered

**Type:** AI Play / rt-play planner. **Status:** open. Found on 2026-12-26 in `start_03_001`.

**Seen:** in the Imperial Subterrane and in the sewers almost every plan contains `gather`. Each time the answer is `ground_outside`, and the next move is a search for the exits. The run at turns 4731 and 4854 shows it twice within 25 seconds.

**Cost:** little time, but the step takes a place in the plan, and the look for exits that follows replaces the way she was already on.

**Idea:** offer `gather` to the planner only where the senses list something that can be picked, or outdoors. When it is planned all the same, drop the step and go on with the next one.
