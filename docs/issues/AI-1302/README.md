**AI Play Issue.** A character on a ledge that only a deep drop leaves stays there, although the health would bear the fall.

- Seen: `vanilla_new_evil_129` (Veyrala), The Bowels (cell with `00026C41`), steps 869-887, incident #823. At turn 37648, running past a fight, Veyrala was thrown from (262,160,1651) to (-353,-414,2255) within 55 frames and came down on a ledge at z 1492. The fall of 763 units cost 78 of 311 health.
- From there 18 steps: every walk ended `no_safe_route` ("No connected path down. Stay on this level ..."), attacks on the foes 880 units below were refused. A `retreat` led over the edge by chance; the fall of about 890 ended in lava-level ground without loss, and play went on.
- Gap: the floor map takes falls up to 500 units as a way (`solid.FALL`), and nothing asks what a deeper one costs when there is no other way.
- Idea: when no walk leads off the floor she stands on, offer "let yourself down here: about N health" for falls the health bears, with a margin.
- Also open: what threw Veyrala 600 units up in one step. No blow, no loss of health. Once in this session.
