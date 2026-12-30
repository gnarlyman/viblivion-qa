# Armor and weapons from a plugin count as nothing worn

**AI Play / gear.** Seen in `batch1_good_145` and `_146` (build 407), raw incident #82.

`apparel.load` read `Oblivion.esm` only. The Boots of the Crusader (`01000EBB`, `Knights.esp`) are not in it, so
the readiness score said `feet: empty` with the boots on. In `_146` the planner then swapped the relic for the
Imperial Dragon Boots "to restore protection to the empty feet slot", with which the bridge to the Mace (AI-956)
is not there.

The catalog now reads all active files in load order.
