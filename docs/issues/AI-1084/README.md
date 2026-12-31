**AI Play Issue.** Raw incident 305. `vanilla_new_good_026` (Brienne) has read all four tablets in Vahtacen ("Vahtacen's Secret", Mages Guild) and cannot go on.

## Cause
The pillar `0004CDE9` (script `MG10GiantColumnSCRIPT`) opens when it is hit by four spells one after the other: Fire Damage, Frost Damage, Damage Magicka, Fortify Magicka. A wrong one sets it back and shocks.
1. **No way to cast at a thing.** The `cast` action only knows a spell that a quest gave her.
2. **The scrolls were left behind.** The chest `00070253` beside Denel holds Sever Magicka (Damage Magicka, touch) and Elevate Magicka (Fortify Magicka, target). `loot` did not take them, and says "already searched" since.
3. **The guide is wrong.** It says "fire, frost, restore magicka, damage magicka".

The same is needed for the rock at Cloud Top (`0001E8C9`, Shock Damage, "Finger of the Mountain").
