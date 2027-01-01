# AI-1212: Two rules for one spike plate: every walk across ends on it

**Class:** AI Play issue (harness, `play/nav/traps.py`).

**Seen:** incident 656, `vanilla_new_good_061` steps 353-385, Vahtacen Lorsel (`0004B77B`). Once the sinking floor plate had cost 77 health, three walks across it ended `hp_drop` a few steps onto it, although none of them lost any health. Each time `rejoin_path` led back off it, and the next walk stepped on it again.

**Cause:** the plate has two owners. `smashers.ride` stands still until it is level again and walks on. `traps.paying` counts the spikes' damage for every step still to go, finds the rest of the way too dear and stops the walk on the plate. Going back from there is as far as going on, and stepping on it again costs another ride.

**Fix:** on a plate `traps.paying` lets her walk on: one ride is its whole price, and it is paid.

**Checked:**
- a test in `tests/test_play_nav_traps.py` with the recorded price (stopped before, goes on now);
- lab `lab_plt1` from `vanilla_new_good_061_t12521`: one `travel` stepped on the plate, rode it down and up and went on across, 364 health all the way. The spikes did not hurt her in the lab, so the *priced* case is covered by the test only, not by the lab.
