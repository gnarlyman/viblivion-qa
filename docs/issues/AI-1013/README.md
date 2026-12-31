**Type:** AI Play Issue. `batch1_neutral_186` (Veyra), Fort Bulwark, "Wisdom of the Ages" stage 40.

**What happened:** By turn 115 all eight things were in the right chests. By its script the game then opens the wall and puts out the fire before the Shield of the Crusader. Veyra did not go there. It opened the empty main chest again and again (turns 116 to 154).

**Causes**
1. Nothing said that the last chest was served. A deposit only said "deposited".
2. Three walks to the shield had failed at turns before that, while the fire still burned. `failed_approaches: 3` stayed on it, though the place had changed.
3. The guide did not say how to see that all eight are in.

**Fix:** After a deposit into a chest that waits for something, and after a statue is turned right, earlier failed walks in that place are forgotten (`skills.place_changed`, the same rule as for an opened gate). The deposit says `chests_served: "8 of 8"`. The guide says what comes after.
