**AI Play Issue** (open, low; all characters). **Not a game bug.**

**Seen:** `batch1_good_134`, `batch1_good_135`, Vanua (`01001850`). Before the Helm is taken, the planner leads the way out from the Shrine door through the Iron Gate `01001855`. It is shut, `travel` ends `stuck` time after time, and the character looks for a lever that does not exist.

**Cause:** the gate opens when somebody walks into the trigger `01001851`: its script calls `NDVanuaExitRef.playgroup forward 1`. The trigger is switched off (record flag 0x800) until the script of the Helm enables it. `levers` knows neither this opener nor the gate: it has no switch, and no path point is named for it, so it is left out of the list of gates.

**Careful with the fix:** the trigger only plays the animation. The variable `open` of the gate stays 0, so the save says "shut" also when it stands open. A mere "gates without a switch are walls" would lock a character in after the Helm. Needed: read `X.playgroup forward` in the scripts of triggers as an opener, and whether that trigger is switched on, from the save (`SavedJournal.there`).

After the Helm the way is open, so this costs time only for those who turn back before it.
