**Class:** AI Play Issue (map of the ways). Seen live, Phase 6 soak, build 406, `batch1_knight_121`, turns 2190-3667.

Urzara looked for "Sigil Stone" to close the gate at Skingrad. The search offered the Great Sigil Stone behind the Great Gate of Bruma (`0002756E`), and it walked 1.6 km into the mountains. The Great Gate is not there before its quest ("Allies for Bruma" was only just running). `travel` ended `at_door` seven times on an empty snow field, `target` was null each time, and the search kept offering the same way. About 400 turns and the gate at Skingrad were lost.

**Cause:** `Atlas._link_by_quest` (AI-680) lets a door that comes only with its quest count as a way "when there is no other". Nothing asks whether the door is there yet.

**Rule wanted:** a door that comes with its quest is a way only when the game says it is there. The quest stage that switches it on is in the scripts; standing at its place, the list of things around tells.

## 2026-12-29: fixed in #229

`quest_spots.doors_to_come`: the save holds the game's own on/off mark for every placed thing, whatever switched it (quest stage, script, talk or parent). A door that only a quest brings is a way when that mark says it is there, or when the game lists it around the character. Checked on real saves: the Great Gate is off for Urzara and on for Elara during its quest; the Painted World is on during its quest and off after it. No list of doors and no quest names in the code.
