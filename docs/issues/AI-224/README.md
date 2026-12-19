# AI-224 · Loose supplies were missing from supply searches

_Formerly H-418._

**Harness / QA Runner, build 135.** The effect screen already recognized restorative potions and repair hammers in container lists. The search discarded those same items when placed individually. Before the change all three loose-item tests returned only a container and the mapped control returned nothing.

Keep the screened base IDs for both uses. Rank observed loose items before unsearched containers. A search can also use the door graph for a few loose placements outside the loaded cell within twelve cell widths. Automatic hints stay local. Suppress known warnings, unmatched owners, previously attempted static pickups and references contradicted by the live sample. An observed item can still be checked again. An item on the map has no live action reference. Check live permission before taking anything. The owned-book exception is for reading alone.

Replayed the [Leyawiin observation](leyawiin.png) at `L5_terra_128` decision 117, cell `0000615B`, using the level 3 rank table from `128_t00132`. The repair search found `000C8576` upstairs and `000C8574` in the basement of the Fighters Guild, with estimated walks of 4,120 and 5,449 units via `00033E31`. Removing the saved ranks in memory suppressed both. No nearby healing or magicka match. In the loaded samples of `128` and `129` no loose restorative was identified. All five screened loose items in `L5_terra_89` were excluded by ownership. None of these checks establishes current stock, access or an actual pickup.

Controls cover misleading potion names, scripted and detrimental items, mismatched form types, live warning changes, previously opened containers, inaccessible cells, enable parents, distance, ownership, blocked entrances, cache reload and a pickup that remains visible.
