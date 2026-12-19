# AI-167 · Compare carried tools and look for unopened containers

_Formerly H-361._

**Harness / QA Runner · fixed locally.** In build 135, `20261216_080944_3917` had nine lockpicks and no saved Agility gains after 328 decisions. The comparison at 269 only showed Sneak as work for Agility. In `L5_terra_82` two hammers and thirteen picks went unmentioned in the comparison.

A rank can rise even when the chest stays shut. `L5_terra_78` tried the same Crumbling Mine chest (`0005804A`) four times, starting with [eight picks and Security 5](before.png) at decision 19. At decision 72 [one pick remained and Security was 7](after.png). Seven losses, no contents screen. `L5_terra_67` at Derelict Mine (`000587C1`) lost one at 136 and [opened the chest](opened.png) at 137. Replaying the logs kept an opening separate from a purchase, an unsuccessful attempt and an abandoned lock.

Plan comparisons now show relevant supplies when inventory is complete. A tool alone adds no rank capacity. `consult opportunities explore` can report possible locks among the mapped containers in an entry cell. `survey locks` searches the current cell. Only recognized [TES4 XLOC layouts](https://github.com/wrye-bash/wrye-bash/blob/dev/Mopy/bash/game/oblivion/records.py#L1927-L1946) with a level or leveled flag and no assigned key count. Exclude known or ambiguous ownership, recently opened chests and live crime warnings. Check lock status and ownership again in play. The index does not establish permission or current contents.

The model chooses whether to investigate. The survey moves previously costly attempts down the list and shows picks spent. At most 24 locks retain losses. Clear the cost on a confirmed opening. Replaying `_78` retained three losses at 26 and seven at 73. Replaying `_67` had one at 136, then none pending at 137. Neither repeated failure nor opening alone demonstrates useful training.

Controls in `test_play_outings.py`, `test_play_progress.py`, `test_play_focus_options.py` and `test_play_world.py` exercise live and cached locations, conditional tools, lock attempts and ownership. The previous implementation lacked lock placements, tool leads and pending-container memory.

`L5_terra_84` started at the same `L5_terra_74_t00828` as `_78`. At the [chest](retry.png) the driver saw one lost pick at decision 23 and three at 28–30. It left the chest with no confirmed opening. Security 5 → 6 in the earned saves. The other run lost seven. These two samples do not establish why Terra stopped earlier. The inventory change measures a different quantity from the game's Locks Picked and Lockpicks Broken counters.
