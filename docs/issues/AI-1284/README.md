**Question:** how does one get on foot from a piece of the paths to the rest? **Owner:** `play/nav/outside.py` (`join`).

Raw incident #766, Veyrala `vanilla_new_evil_123` steps 531-613 (and `vanilla_new_evil_115` step 753): seven walks toward Boethia's Shrine ended "stuck" at (145351, 63872, 7704), a rock face near Doomed Mine. The map had taken Veyrala to Doomed Mine, the visited place nearest to the shrine.

- The path points around Doomed Mine (88) are joined to no others, and neither are those at the shrine (68). So the route went straight at the rock.
- `outside.join` looks for a way on the floors, at most 3,000 units round a start, and only for pieces with a load door on them. The way from the mine is 15,000 units long, the one to the shrine 10,800 with some jumps.
- Of 429 places of the map 6 lie on such a piece.

Fix: a wider map (10,000 units) where the near ones show nothing, jumps allowed there when a way leads back too, and pieces with a place of the map on them looked at as well.

Seen beside it: the planner went back to Doomed Mine by map a second time after the walk from there had failed.

## Seen live
`vanilla_new_evil_124` (Veyrala, 2027-01-02): walked from the Doomed Mine over the joined paths up to the shrine, steps 27-72, spoke with Haekwon, made the offering, and the scene with Boethia played. The hard spot is the jump at (152330, 40960, 14819): about 2,500 frames there, then up. On the way the walk lost some 25,000 frames to a rock that the game's own path leads over (AI-1289).
