# At exactly the carry limit nobody can move, and nothing says why

**Class:** AI Play Issue (`care.encumbrance`)

Brienne (`vanilla_new_good_073`, incident #816) swam for Water Root Pods with 24 repair hammers in the pack. At 500.000 of 500 every walk ended `stuck` (steps 19-32, 36-50, 53-57), and the answers said "the bank or wall in front of you is too steep to climb". The screen said "You are over-encumbered." Later a Buoyancy spell ran out inside Kishashi's house: Brienne could not take one step toward Kishashi, was told to leave, and the door was locked behind them.

**Cause.** The game adds up the weight finer than the three decimals we read (500.0002 > 500). `care.encumbrance` asked for more than the limit, so no `over_encumbered`, no offer to drop things, and the wrong hint. Measured over eight sessions: 92 steps forward at exactly the limit, none moved; at up to 2 below it, 30 of 31 did.

**Fix.** Equal counts as too heavy. Who picks things up keeps a hair free (`belongings.full`, `loot.how_many`, `shed._room`).
