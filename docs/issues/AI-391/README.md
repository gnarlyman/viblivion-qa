# AI-391: the spot a quest waits at

**Status: FIXED on 2026-12-24, seen live.** In `shara_after_030` she surveyed "Legacy Lost" in the guild basement in Chorrol. The way
led through two doors and over the map to the spot. 972 units from it the quest moved on, and at once a second time, because the
ogres were dead already: 12 decisions, 11 of them without a question to the model.

## Seen

"Legacy Lost" goes on once the player is within 1,000 units of a marker at the farm Weatherleah. `shara_after_029` killed the
three ogres there, and her nearest point was 1,031 units off. The journal kept saying "I should head out there now".

She spent 77 decisions on it in three visits (decisions 6 to 93, without the training in between): into the house five
times, to the map marker four times, twelve looks at the journal, and twice back to Guilbert, where the only answer was "I haven't found
it". The survey knew the map marker and the house. Neither is the point the script measures from. A player has the
arrow of the compass for that.

## Fix

- `quest_spots.py` reads the quest scripts for "the player is near this thing, so the quest moves on". 26 quests have such
  spots, 47 in all.
- Only spots where coming there is enough. A script that also asks for an item, a companion or an earlier talk is left out.
- `travel` and `survey` with the title of the quest lead to the spot. The journal and her list of goals say so.
- Two houses are called Weatherleah, and no way leads to one of them. It no longer keeps a walk to the other from going on by
  itself (`onward._found`).
- Close by she is told, with the distance. Once she has stood there she is not told again.

## Not covered

- 95 scripts on things in the world, instead of on the quest, measure the distance too.
- Spots that hang on a person who walks about.
