**Classification:** AI Play Issue (harness). Not a game bug.

**Seen:** `batch1_neutral_209` (Veyra), raw incident #426. The plan wanted Pilgrim's Grace (a power) for more Personality before a talk with Modryn Oreyn. The spell lookup listed it, and `cast` said that there is no such spell.

**Cause:** `quest_uses.to_herself` took only things of the kind "spell". Powers and lesser powers were left out.

**Fix:** they are cast like her own spells, through the powers tab. A power that works once a day and is used says so ("recharging") instead of being tried again.
