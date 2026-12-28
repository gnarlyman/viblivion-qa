# In the water every heal step is a single cast

**AI Play Issue**, harness code. Not a game bug.

**Seen:** `batch1_good_071` (build 398) hunted Rumare slaughterfish near Weye. Model turns 138 to 148 hold seven `heal` steps, each with one cast of Heal Major Wounds for 23 health, and each ended `partial`. That is seven decisions for 161 health. The first ended with 170 magicka left, at 33 a cast.

**Cause:** `care._Recovery.surface_cast` casts once by design. On land `cast_heal` goes on until she is healed.

**Fix:** go on casting in the water for as long as each cast helps, the magicka is enough for another, and no enemy is within 1200 units. All checks before and after each cast stay as they are.
