# A thing that only the quest's mark points at is not named, so it is looked for under the journal's word

**Class:** AI play (harness), quests. Seen in `batch1_neutral_217` (Veyra), t119-t149, 2027-01-01 03:19-03:23 MST. Quest "Goblin Trouble" (MS46).

## What happened
The journal says to "recover the Totem Head from the goblins in Timberscar Cave". Veyra went into the cave twice. A search for "Totem Head" or "Totem" found nothing, and one for "Goblin Trouble" listed goblins. Veyra left again, and the planner noted "no way left" and turned to the other way, killing the shaman.

## Cause
The thing is called Goblin Totem Staff, `0002FEC4`, and lies in Timberscar Hollow. No script of the quest asks for it. Only the quest's own target says so, at stage 20. `quest_things` read scripts and lines of dialogue, not the targets.

## Fix
`quest_things._marked`: a thing with a name that a quest's target marks at one stage is a thing that the quest waits for, if no script asks for another one at that stage. The journal note then says: "It goes on once you have the Goblin Totem Staff (Timberscar Hollow). travel with query "Goblin Trouble" goes there and takes it."

New with this in the game data: Goblin Trouble, Misdirection (Hrormir's Icestaff), Taking Care of Lex (Imperial Legion Seal), Affairs of a Wizard, Blood of the Daedra (Modern Heretics), Following a Lead (Traitor's Diary).

## Open
Named chests, doors, switches and creatures that only a target marks are still not told for a quest's title (the shaman of Cracked Wood Cave is one).
