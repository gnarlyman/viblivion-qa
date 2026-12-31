**Harness / QA issue (AI play).** `batch1_neutral_198`, `_199` and `_200` stalled one after the other in Atatar ("Azani Blackheart").

"Modryn Oreyn leads the way" was put before every step of the plan, 19 times, and each time `follow` ended `stationary`: Oreyn stood 45 units away, because Oreyn **follows** Veyra in Atatar. Each waited for the other. The shim's record said so (`follows: 1`, the game's own list of who follows the player).

**Cause:** the escort package holds while `GetInCell Atatar == 0`. The game's `GetInCell` compares the *beginning* of the cell's editor ID, so it is also true in Haelia Dagon, Haelia Anga and Loria. `guides.holds` compares one single cell, so in the deeper parts it took the escort for active.

**Fix:** `guides.now` leaves out whoever is on the game's list of followers (`companions.followers`). When somebody really begins to lead, they are off that list.

**Open:** `guides.holds` (and `hearsay`, function 67) still compare one cell instead of the beginning of its name.
