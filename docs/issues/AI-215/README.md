# AI-215 · Use saved journal mentions for guide searches by person or qualified title

_Formerly H-409._

**Harness / QA Runner, build 135.** `L5_terra_122` decision 52 asked about Rosentia and received no match despite accepting her staff. `L5_terra_123` decision 29 asked for “Mazoga the Orc Fisherman's Rock” and received an unrelated chapter on Fallen Rock Cave. Terra subsequently tried following a stationary escort who expected the player to lead.

For self-directed guide queries, recognize a single complete multiword quest title from the saved journal within a longer question. When a guide search otherwise misses, a whole phrase in one quest’s recorded text can recover that quest by title. Use only entries actually saved, reject ambiguities and exclude completed or pending mentions. Show the latest verified journal text. Keep hypothetical reference material separate. Explicit chapter pages stay unchanged.

Replaying the two questions through `PlaySession._skill_for` using `122_t00554` and `123_t00187` returns Whom Gods Annoy with the instruction to head to Darkfathom Cave, and Mazoga the Orc with the instruction to lead her north and let her speak first. Both failures reproduced in tests before the respective changes. Controls cover partial names, unseen variants, stale updates, completions, ambiguous mentions and explicit pages.
