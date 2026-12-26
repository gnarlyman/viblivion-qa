# AI-495: Which thing a quest waits for

**Status: FIXED on 2026-12-24, seen live.**

## Seen

"I need to search Falcar's quarters for any sign of his recommendation letter." `onward_try_047` opened seven chests, cupboards and desks
there, went off to pick flowers, and began again. The quest goes on with the black soul gem in one chest of drawers. That belongs to the
guild's officers, so taking it is theft.

## Fix

The scripts of the quests and of the things say what a quest waits for, and the game data where it lies. A survey for the quest then leads
there. If the only way on is a theft, she is told so, and the quest stays in the log. Since 25 December her moral compass decides
whether she takes it ([AI-553](../AI-553/README.md)).

A first version named the Armor of Tiber Septim to Shara while the last cursed Blade, which comes before it, was still to find. It sent her
out of Sancre Tor (`shara_after_064`, decisions 1 to 8). Now a thing is not named while an earlier step of the quest is open to her. That
holds back 207 of 410 quest stages.

Live: `onward_try_049` left the Cheydinhal Recommendation in the log instead of stealing (decision 1).

`quest_things.py`, `quest_spots.py`, `tracker.py`, `vision.py`. Tests: `tests/test_play_quest_things.py`.
