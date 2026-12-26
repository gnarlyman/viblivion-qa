# AI-707: A look round for "Necromancer" led to a cave near Bravil

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_shara_52`

The plan said to look for the necromancers who lay in wait near Skingrad. The search found the nearest one in the game data, in a cave near Bravil. The harness took the map there, twice.

**Cause:** when a plan looks for somebody by name, the harness goes on to them by itself. That is right for a person, but not for a name that many share.

**Fix**, for every character: if more than three people or beasts have the name, the harness goes on only to one within 8,000 units in the same place. A plan that says to travel to one still does.

Test: `tests/test_play_onward.py`.
