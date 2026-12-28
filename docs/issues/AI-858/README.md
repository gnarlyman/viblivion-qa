# A plan's staff is never put in hand: it is looked for among the armor

**AI Play Issue**, harness code. Not a game bug.

**Seen:** the `wear` step failed on each of the four tries with a staff in the sessions 062 to 075: Greater Staff of Fire (`batch1_neutral_075` turns 3682 and 3690, in a fight with two necromancers and their dead) and Staff of Storms (`batch1_knight_064` turns 222 and 253). The answer was "The game did not put Greater Staff of Fire on." In the recorded steps the pack stood on the armor tab, and the staff was never clicked.

**Cause:** `loot._Search.wear` picks the tab by the weapon catalog. `apparel._weapon` drops weapons without damage of their own, and that is every staff. So a staff counted as armor. `ranged.take`, which draws a staff for a hard fight, names the weapons tab itself and is not affected.

**Fix:** a thing she carries whose form is a weapon is looked for on the weapons tab, and a blow is finished first, as for other weapons.

**Not this bug:** `batch1_good_069` failed three times with the Ring of the Vipereye. She was inside Henantier's dream, and her pack held only the Dreamworld Amulet.

## Fixed 2026-12-28 (PR #123)
Replays from `batch1_neutral_075_t03489` on build 398: with the old code (`lab_ai858_old2`) the `wear` step ends `not_put_on`, with the new code (`lab_ai858_new2`) the Greater Staff of Fire is in hand. Not yet seen in a career.
