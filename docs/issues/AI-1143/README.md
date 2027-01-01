**Domain:** Harness / AI play. Found in `vanilla_new_good_048` (raw incident #453), Vahtacen Lorsel `0004B77B`, decisions 443â€“466. Same pit as in AI-1129.

**What happened.** Brienne walked onto the cover of the spike pit `0004D476` (`ARTrapSpikePit01`) again and again and fell in. 13 recorded walks of 046 and 5 of 048 ended in the pit.

**Cause.**
- The trap has no trigger area. Its cover (480 x 480 units, in a tile of 512) sinks by itself under whoever treads on it. Route prices, loot offers and the rule "leave the area first" know areas only, so none of them knew this trap.
- The cover rises again with her after about six seconds, and sinks anew ten seconds after the last time. She stood still on it to heal (step 21283â€“21296) and fell a second time.
- The warning said "turn back, take another way". At several of the 13 such pits the cover fills the whole crossing, and there is no other way close by. Falling in cost 0â€“59 health, and the lift always brought her out.

**Fix.** The cover is an area like those of other traps (size from the model). Routes pay for a way over it, things behind it are not offered as loot by the way, and after a fall she waits for the cover to rise and walks off it, on the far side if there is a path, before she does anything else. The special "no way past a pit" rule is gone.

**Places:** refs `00093BCF, 00093BCB, 000A0712, 00091E3E, 00085085, 0004A7CC, 00025DCD, 0002B02E, 0004D476, 000A0EA1, 0004C3A2, 0009D7AC, 00047FD5`.
