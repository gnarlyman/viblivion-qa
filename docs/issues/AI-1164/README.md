**AI play issue.** `batch1_knight_215` (Urzara) drowned at full health, 2027-01-01 01:33, turns 845-856.

**What happened:** The plan said "travel Bravil". The walk went to "Trap Door to Bravil Wizard's Grotto", on the bed of Niben Bay, 3,130 below the surface. Water Breathing (Buoyancy) was cast on the way down and ran out there. The grotto is under water as well. Back at the door Urzara had 23 seconds of air and 220 magicka, swam up for 31 seconds, and died 224 units below the surface.

**Cause:**
1. `breath.ends` uses a spell or potion only while there is still time to get up without it. Too deep for the air that is left, it did nothing, although only the spell could help. `skills.surface` asked once, at the start.
2. `world.search("Bravil")` ranks by distance alone. The grotto came first, the gate of the town third, and from inside Nenalata the gate was not among the six results at all.

**Fix:**
- `breath.helped`: when air and health do not last up to the surface, the potion or spell is used at once (two tries a dive), also in the middle of the way up.
- `world.search`: doors that lead to the very place that was named come first, those outdoors or in the place where the character stands. Checked on the real map for Bravil, Cheydinhal, Kvatch, Skingrad, Bruma, Fort Farragut, Umbacano Manor.

**Also:** the trip was for Marz, who is gone for good (AI-1160, merged after this session had begun).

**Open:** nothing weighs the depth of a door under water before the dive begins.
