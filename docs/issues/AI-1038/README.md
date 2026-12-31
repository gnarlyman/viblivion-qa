**AI Play Issue.** In Mankar Camoran's palace (`batch1_knight_186`, model turns 332-354, 23:50-23:57 MST) Urzara killed Raven Camoran, then Ruma, and both stood up again with full health. They spent about two and a half minutes on foes who return. Mankar's health stood still at 102 for a large part of that time. Won in the end: the planner saw them revive (plan of turn 349: "the children revive, so concentrate on wounded Mankar"), and Mankar died at 23:56:58.

**What the game says:** `RavenCamoranScript` (00022CFA) and `MQ06RumaScript` (0001FB1A): `OnDeath` sets a timer of 20 s, plus 2 s for the effect, then a bare `resurrect`, while quest stage MQ15 is 70 to 88. The same pattern (an actor whose own script calls `resurrect` on itself) is in other scripts too: the Priests of Order (`SEOrderPriest1ResurrectSCRIPT`, while their obelisk is active) and the monsters and Mythic Dawn of the Savage Garden.

**Not known to the play code:** nothing in the fight choice or in the planner's view says that a foe comes back, or how soon.

**Idea (not started):** read it from the scripts for every kind of foe and tell it with the foe ("comes back 22 s after it falls, while ..."), so that whoever does not return is fought first. Also: seen dead and alive again is proof without any script.
