**AI Play Issue** (path data; all characters)

**Seen:** `batch1_good_133`, Shrine of the Crusader (`01001E1A`). At t6704-6707 Elara climbs the broken edge at (-2026, -308), the only way to the door `01001E29` (The Lost Catacombs), and turns round once on top. At t6754 stuck at the end of a tunnel, (-1898, 424). From then on each search says of all three doors "it is on another level, and no way there is known"; at t7404 the character leaves the Shrine.

**Cause:** `NavGrid.block` deletes a link in `gaps`/`drops` at the first hold-up. That is right for links that are only supposed (`_join_gaps`, `_add_drops`). The ways of `crossings`, `rooms`, `ledges` and `jumps`, which were found on the real floors, were in the same sets. Two short steps on the edge (12 and 7 units, then 50 up) counted as held up, and the link (-2026,-308) to (-2250,-100) was gone for the rest of the session.

**Proof:** with that link barred, the planner gives exactly the recorded walk into the tunnel; with it, the right way from each recorded spot.

**Fix:** ways found on the floors are noted (`NavGrid.found`). They get dearer first (600, then 4000), and are given up only at the third hold-up. Supposed links still go at once.
