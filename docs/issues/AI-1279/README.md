## AI Play Issue — the way leads to a gate that is not in the world

**Seen:** Veyrala (`vanilla_new_evil`) walked to the Cheydinhal Oblivion Gate (`00026F12`) in sessions 115, 117 and 121. Seven walks ended "stuck", 24,125 frames in all. A rock lies there and no gate.

**Cause:** the gate hangs on the marker `000613C4`, and its quest switches that on. Veyrala never began the quest, so the gate is off and the rock `00185DA2`, which hangs on the same marker the other way round, is there. `quest_spots.doors_to_come` knew only doors that a quest script names itself, not doors that hang on a switch.

**How common:** 43 load doors hang on a switch. On the six newest saves 15 to 23 of them are not there. In 30 sessions 39 survey rows led to such a door.

**Fix:** `switches.py` (who or what is kept out by a switch) now knows load doors too, and `doors_to_come` asks it. What the save says of the door itself counts more, and a door that is around the character counts as there.

**Check on recorded play:** 30 sessions. Two doors on the Bloated Float (`0007BADF`, `0007BAE1`) looked like a contradiction. They are not: the saves show them switched on during that quest and off afterwards.

**2027-01-02:** merged as #586. Not yet seen in a live career.

### 2027-01-02: the same in Xeddefen (raw #778), code from before #586

Urzara 239 tried the door `000106B1` from the Fane to the Great Chamber 11 times and stood on fallen stones each time. That door hangs on `SE08FaneRubbleREF` the other way round: it is there only while the rubble is not. `switches.doors_out` names it correctly for all six saves, so sessions with #586 leave it out.

### 2027-01-02: still offered with #586 (raw #777, `batch1_knight_240`)

With #586 Urzara was sent to `000106B1` five more times (steps 133-159), each walk ended "wrong_floor" on the rubble. `doors_to_come` names the door on all 24 saves looked at, but two places went past it:

1. `world.search` leaves barred doors out only while something else fits. Asked for by its number, the door was all there was, and came as a walk of 10,902 units.
2. `afoot.open_ways` (the "untried" doors of an expedition) did not ask `doors_to_come`, so the planner read again and again that this door was left to try.

Now the survey says "it is not there now: only a quest brings it, or clears what lies in its place" and offers no walk, and the expedition tells the door as one for later, with the same words. A door that a quest of hers points to stays open to choose: it may have come since the last save.

**Seen live (#597), `batch1_knight_241` steps 0-11:** the plan asked for `000106B1` once more, the survey said "it is not there now: only a quest brings it, or clears what lies in its place", and no step was walked. Ten decisions later Urzara's plan said "Xeddefen's accessible routes are exhausted" and turned to Knotbone Juncture.
