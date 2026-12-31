**AI Play Issue (minor).** `loot` misses a tiny thing that `go_to` had just brought under the crosshair.

`batch1_knight_180`, Museum of Oddities (raw incident #223). The Ring of Desiccation `00078779` (drawn radius 1.9) lies in an open Glass Display. `go_to` had it under the crosshair four times. Without any movement the game's target changed from the ring to the display some 60 frames later, and `loot 00078779` (turns 325, 334) then looked about for 20-50 steps, never hit the ring again and said `arrived_no_target`. At turn 337 `go_to` and then a plain `activate` took it. `The Coming Storm` was finished a minute later.

Cost: about 3 minutes, plus two listens of 6,000-7,000 frames that the planner asked for in order to be unseen.

To find out: why the target changes while she stands still, and why the looks of `skills._aim` miss the ring when they return to the very same yaw and pitch (139.7, 45.5) that had hit it.
