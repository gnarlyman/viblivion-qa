## AI Play Issue — the way leads to a gate that is not in the world

**Seen:** Veyrala (`vanilla_new_evil`) walked to the Cheydinhal Oblivion Gate (`00026F12`) in sessions 115, 117 and 121. Seven walks ended "stuck", 24,125 frames in all. A rock lies there and no gate.

**Cause:** the gate hangs on the marker `000613C4`, and its quest switches that on. Veyrala never began the quest, so the gate is off and the rock `00185DA2`, which hangs on the same marker the other way round, is there. `quest_spots.doors_to_come` knew only doors that a quest script names itself, not doors that hang on a switch.

**How common:** 43 load doors hang on a switch. On the six newest saves 15 to 23 of them are not there. In 30 sessions 39 survey rows led to such a door.

**Fix:** `switches.py` (who or what is kept out by a switch) now knows load doors too, and `doors_to_come` asks it. What the save says of the door itself counts more, and a door that is around the character counts as there.

**Check on recorded play:** 30 sessions. Two doors on the Bloated Float (`0007BADF`, `0007BAE1`) looked like a contradiction. They are not: the saves show them switched on during that quest and off afterwards.

**2027-01-02:** merged as #586. Not yet seen in a live career.
