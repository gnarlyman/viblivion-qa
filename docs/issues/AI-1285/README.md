**Question:** does this enemy matter now? **Owner:** `play/reach.py` (`observe`).

Raw incident #769, Brienne `vanilla_new_good_069` steps 533-578, Vahtacen Lorsel: 18 decisions without progress. A Gloom Wraith (`FF008634`) stood in a niche behind the wall at (1359, -1737), 150 to 700 units from the way, for 13,000 frames. It never moved, never saw Brienne, and the game gave it no way (`can_reach` 0). Every walk past it ended "an enemy is coming", and each attack ended "stuck" or "unreachable". Elara (`batch1_good_233`) had the same at the same wraith, nine times.

Why it counted: our map of paths shows a way to it, and within 300 units an enemy counted whatever the game says.

Measured in the newest 32 sessions: an enemy on one spot for 600 frames, unseen and without a way, 34 times. None took a blow in the next 30 seconds.

Fix: such an enemy is `away` until it moves, sees the character or gets a way.

Still open: the planner goes for "Ancient Elven Helm" although "Vahtacen's Secret" is shut for good for Brienne (see AI-1248).
