**AI Play Issue.** A walk to an outdoor door ends behind a wall when the nearest path point is not the one the floor joins.

## Seen
Veyrala (`vanilla_new_evil_115`, steps 573–600) at Fort Homestead, door `0001750B` at (22142, 32675, 766): "stuck" seven times, then the fort was given up. Its yard is walled W, N and E and opens only to the south. The walk took the path points nearest in a straight line, (21760, 33024) and (22784, 32768), both behind the walls. The point that the floor joins is (22192, 31603, 764), 1,016 units to the south.

## How often
All 1,151 outdoor load doors were measured on the real floors (`solid`): 1,067 fine, 9 not joined to their nearest path point at all, 19 only by a long way round, 11 with no path point near, 45 without any way on foot (islands and planes; unchanged here).

Wrong or long: `00013176 0003FACC 00024348 00016B99 00055BD5 000CD525 00027806 0002BE61 01002689 00016B96 0002AC78 00016BAD 0001316B 0001756D 00031EFA 00016FC8 0002B3E4 00059102 0004B762 0000090E 0001750B 04002093 000277F8 00017569 00016FD3 0002BA90 00014970 00017579`

## Cause
Indoors every door without a straight leg to the paths gets the way the floors show (`nav/rooms.py`). Outdoors only loose pieces of the paths did (`nav/outside.py`); a door itself did not.

## Fix
`nav/outside.py` gives such a door its real way once, for all characters, and that way is the only one to and from it.

Merged as #554. 18 of the 28 doors get their real way in; the other 10 stay as they were (mostly: one can jump down from them, and no way leads back up). Offline, routes to all 18 from up to eight sides end at the door by that way. Not seen live yet.
