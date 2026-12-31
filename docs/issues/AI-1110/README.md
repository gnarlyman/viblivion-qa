**AI Play Issue** (harness).

`batch1_knight_202` (Urzara) stalled at turn 264, and `batch1_knight_203` began in the same spot: in the water of Anvil's harbour, between a ship's hull and the quay wall (about [-193410, -33250, -30]). They had slid off a ship on the way to Varulae. Every `travel` and `go_to` ended `stuck`; frame t1329 shows the hull and the quay.

**Cause:** the search over the ground (`footing.past`) looks at most 2,000 units to each side. All paths there are 230 units up on the docks. The only way ashore is a swim west, then back along the quay: 6,500 units, up to 2,900 to the side.

**Fix:** somebody who stands or swims in open water and finds no way looks 3,000 units far. That takes about 5 seconds, and only then.

**Checked in the game** (lab `lab_ashore1`, from `batch1_knight_202_t07693`): one `go_to` led from that spot to the door of Lelles' Quality Merchandise, a second walk on to The Flowing Bowl.

**Open:** the way to Varulae led off the ship's side into the water.
