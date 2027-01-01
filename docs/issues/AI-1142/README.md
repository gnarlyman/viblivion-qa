# With the Skeleton Key in the pack, Auto Attempt gives up after one try

**Classification:** AI play issue (harness). **Found by:** incident #450, `batch1_neutral_210`, decisions 642, 690, 714, 719, 723 (also 264, 422 and `batch1_neutral_203` 351).

Veyra carries the Skeleton Key (`0000000B`) and 56 lockpicks. The menu counts both: 57. The key never breaks, so after a miss nothing in the menu changes. `skills.menu_select` calls that `unconfirmed`, and `locks.pick` takes it for a click that did not land and stops: "It is still shut. Look for the key." All 8 recorded "shut, none broken" results of the six careers are Veyra's; everybody else breaks picks and goes on.

**Also wrong:** picks are counted as if they could run out, so locks are refused or passed by with the key in the pack.

**Fix:** with the Skeleton Key a miss counts as a try, and the number of picks is no limit.
