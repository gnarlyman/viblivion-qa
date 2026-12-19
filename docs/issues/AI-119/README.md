# AI-119 · The planner left a connected indoor route through a wall

_Formerly H-313._

**Harness / QA Runner · fixed locally** in `navgrid.NavGrid.route`. Build 135, `field_training`.

After an Arena win in `L5_terra_36`, the return trip from `t02244` started upstairs at (1086,2444,6372). The planner left the grid near (1587,2545,6056) for a 226-unit direct approach toward (1468,2353,6057). That final segment went through [masonry](wall.png). The same target was repeatedly out of reach. A valid path followed the corridor to the other side.

For indoor land travel, first search between nearby, floor-compatible anchors using real edges and the existing risk and avoidance costs. If either end lacks an anchor or that bounded search fails, allow the usual partial path. `tests/test_play_navgrid_interior.py` reproduces a partition where either end could skip a detour. The old planner failed. Both directions now pass, along with open-water, avoided-node and search-budget controls.

From that exact save, `L5_terra_39` decisions 0–1 walked around the partition via (1715,2902) and (1819,2098) and [reached Owyn](arrived.png). The first call reached its time limit. The second arrived. Decision 2 activated him. `t00088` (SHA-256 prefix `2047eff7740f`) confirms gold 4 → 54. This is a targeted development retry.
