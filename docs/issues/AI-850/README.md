# AI-850: With a second copy in the pack, worn-out gear is never noticed and the copy is never sold

**AI Play** · asked by the user on 2026-12-28 ("why do several gear items not show durability", "why do they carry a second copy")

**Seen:** the gear panel showed no durability for four pieces of `batch1_good`. In its last save (`batch1_good_061_t07072`) those pieces were:

| Piece | Copy she wears | Copy in the pack |
|---|---|---|
| Daedric Cuirass | 0 | whole |
| Daedric Greaves | 0 | whole |
| Orcish Gauntlets | 0 | whole |
| Daedric Boots | 53 of 1,350 | 1,287 |

Armor at 0 protects from nothing. The game's own lists agree: in `batch1_good_061`, turn 293, the worn gauntlets show condition 0 and armor 0, those in the pack 100 and 5. `batch1_neutral` wears Ebony Boots and Orcish Greaves at 0 (`batch1_neutral_067_t00941`).

**Why there is a second copy:** she takes it from a dead enemy as a valuable, to sell it. A Daedric Cuirass is worth 4,800 gold.

| Piece | Second copy taken |
|---|---|
| Orcish Gauntlets | `batch1_good_045`, turn 1185, body of Kylius Lonavo |
| Daedric Cuirass | `batch1_good_055`, turn 94 |
| Daedric Greaves | `batch1_good_055`, turn 1712 |
| Daedric Boots | `batch1_good_060`, turn 5241 |

**Why it is never sold:** `market.unused` leaves out everything with the name of a worn thing, so that the worn one is not sold by mistake.

**Why nobody noticed the wear:** the harness knows an item by its kind and not by its copy. With two of a kind, `probe_saves.inventory_and_wear` gave no reading, so the gear panel, the wish to repair, the hammers and the smith knew nothing of it.

**What it need not guess:** the save marks the worn copy, and gives the health of each.

**Fix:**
- The save is read for the worn copy and for the best one in the pack.
- `repair`, and dressing after a search, put the better copy on when it is better by 20 points, or when the worn one is broken.
- Hammers go to the best copy, which is the one she wears.
- The worse copies are for sale. In a shop only a row that shows a lower condition than another one of the same name is sold.
- The gear panel shows the durability of the worn copy.

## Verified 2026-12-28
Merged in PR #113 (`c8b4d868`). Replay `lab_ai850_a` of `batch1_good_061_t07072`, build 398: one `repair` put on the sound cuirass, greaves and gauntlets (0 before, 100 after) and the better boots (3 before, 95 after).

**Live:** the careers were restarted with it at 00:26. In the first save of each session everything worn is at 95 or better, but for the sword of `batch1_knight_061` (64). The gear panel shows a value for every piece (`batch1_good_063`, `batch1_neutral_068`, `batch1_knight_061`).

**Not yet seen:** the sale of a worse copy in a shop. Covered by tests only.
