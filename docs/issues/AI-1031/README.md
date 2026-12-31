**Classification:** AI Play Issue (harness, not the game).

**Seen:** `batch1_good_183`, incident 229, "Stuck in Crucible for 18 decisions". Elara looked for Din's Ashes again and again: three trips to Ebrocca in `batch1_good_179` and one more in `batch1_good_183`.

**Cause:** Elara had taken the ashes from the Gilded Urn in Ebrocca, Crematorium (`batch1_good_177` turn 36) and gave them to Una Armina for 200 gold (turn 58). `survey` leaves out containers that were already searched, so from then on it only said "Nothing by that name is known here". The planner took that for "not found yet".

**Fix:** `shelves.note` now answers the question "did she already empty every container that surely had it?". If so, and the thing is not in the pack, the survey says that she has been through them, names them, and says not to look again. Nothing is said while one container is still full, when the game fills one up again, or when she has the thing with her.

**Evidence:** with the real game data the survey names "Gilded Urn (Ebrocca, Crematorium)" once the urn is searched, and "Surely in a container" before. Test: `test_what_she_has_taken_out_and_given_away_is_not_looked_for_again`.

**Not verified in a live career yet.**
