**AI Play Issue (harness).** Raw incident 309; the user saw it on the stream (2026-12-31, about 09:45 MST).

## What happened
`batch1_knight_195` (Urzara) went in and out of Swampy Cave 18 times in "Mystery at Harlun's Watch", for about 50 minutes after the last troll was dead.

## Cause
The quest (`FGC10Swamp`) can end its two parts in either order: stage 35 = all fifteen trolls dead, stage 40 = the townsfolk's corpses found. Urzara found the corpses first (40), then killed the last troll (35). The game then wrote "I've killed all of the trolls... I should report what I've found to Drarana Thelis" (stage 35, written only if 40 is done).

The harness took the entry of the highest stage number (40): "I should make sure to clear out all the remaining trolls". The walkthrough step for 35-40 said "Kill every troll" as well.

Not a game fault: the save has the counter at 15, stage 35 done and the right entry as the newest one. 30 quests of the base game have log entries with such conditions.

## Fix (owner of "how far is this quest?": `play/quest_log.py`)
- The conditions of a log entry are read from the game data. An entry counts as far as the stages it asks for.
- The live journal gives the entry of an earlier stage if that was written for somebody who is as far as the highest one.
- The guide drops parts in any order once all are over; the step of this quest is split into its parts.

## Checked
On three saves of Urzara (`batch1_knight_195_t11176`, `t11353`, `t22619`) and in tests with the live order of events.

## Still open
Nothing yet stops a character from searching the same place again and again without any change, whatever the reason. That second layer is to be agreed with agy.
