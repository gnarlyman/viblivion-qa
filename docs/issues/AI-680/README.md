# AI-680: "No route" to the open Great Gate before Bruma

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_life_29`

The Great Gate opened in the Battle for Bruma, and the journal said to enter it at once. Mazgra asked for it six times. Each `travel` answered "no route", so Mazgra fought on outside until Martin was slain.

**Cause:** the gate is switched off until its quest gets that far. The world map left such doors out as ways, also after they had appeared. 24 doors in the game are like this, among them the way into the Temple of the One and the way out of the Painted World.

**Fix**, for every character: such a door counts as a way when no other leads there. The answer says that it comes only once its quest has got that far. A door that is always there still comes first, however far away it is.

The world map is built again once per computer (about 20 seconds), so the first start takes longer.

Not yet seen in the game.

Test: `tests/test_play_world.py`.
