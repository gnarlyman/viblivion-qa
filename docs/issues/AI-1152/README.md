**AI Play Issue.** Seen in `batch1_good_210` (Elara), which ended "stalled" after 875 decisions without a finished quest.

## What happened
1. **The bought house was nowhere (about 60 decisions, t701-773).** Elara had bought the shack on the Waterfront and searched 18 times for "My Imperial City House" and "Wooden Door to My Imperial City House". The game data calls that cell "Shack for Sale" (`000477C8`, door `000477F1`). The quest renames it with `SetCellFullName` when it is bought, and the place index did not know that.
2. **A merchant was given up right after a trade (t793, 794, 803).** Sergius Verus (`0001D209`) had his shop open at t785. The failed walks to him from before (3 at t783) were never forgotten, so the next `ask` was refused: "Unreachable this session".
3. Asked him for "House Bedroom Area", which does not exist for this house. Covered by AI-1137 (#453).

## Cause and fix
- Owner of place names: `play/world.py`. It now reads the renames from the quest scripts. All seven houses for sale have one. Places are shown with both names: "My Imperial City House (Shack for Sale until it is yours)".
- A search for "<some> door to X" that finds nothing now looks for X (`play/vision.py`).
- Owner of failed walks: `play/skills.py`. A walk that arrives clears the earlier failures to the same target.

## Not checked
Not yet seen in a live career.
