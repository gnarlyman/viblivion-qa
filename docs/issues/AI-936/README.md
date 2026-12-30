# {ID}: Runs in a circle between two floors though the door is on the one she stands on

**Class:** AI Play / nav (harness). Raw incident #50. **Fixed by #190 (`bc8713a4`).**

**Seen:** `batch1_knight_103` turns 8140 to 8556, The Anguish Keep (`0004D600`). On the way to the exit `0004D67E` the doors `0004D682` and `0004F806` had brought Urzara to its floor. The next step was "the next door to its floor", which was the door just used, and the round began again.

**Check with today's planner:** from the upper floor it names the same two doors, and at the arrival point (8, 1112, -233) no door is left: she walks to the exit.
