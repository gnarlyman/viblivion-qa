# AI-557: She took the map past the ambush she was the bait for

**AI Play / Quests** · fixed in code and tests

"Follow the Gold Road towards Kvatch", says the journal of the Anvil Recommendation. The rogue mages set out when she comes to a mark beside the road. That
sets a variable in the quest's script and no stage, and only stages were read ([AI-391](../AI-391/README.md)). So `travel` with the title of the quest found
nothing, and `travel Kvatch` took the map. In `rt_shara_08` the planner noticed by itself and had her walk the road from the inn. That took four minutes.

- Spots where only a scene begins are read from the game data too, when the quest stands at exactly the stage that waits for it. There are seven, in six
  quests: the Gold Road, the Border Watch, the cave of the necromancer king and others. A spot that moves the quest itself comes first.
- The planner can say "walk there": `travel` with `on_foot`.

Tests: `tests/test_play_quest_spots.py`, `tests/test_rt_play_life.py`.
