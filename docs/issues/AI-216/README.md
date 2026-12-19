# AI-216 · Local scenery was missing from destination searches

_Formerly H-410._

**Harness / QA Runner, build 135.** In `L5_terra_122` the saved journal told the player to proceed inside Darkfathom Cave. The only search result for “Shrine of Sheogorath” at decision 142 required taking the [exit](exit.png) and walking another 69,613 units outside. Searching for “altar” suggested containers in other cells. The route was consistent with those targets. The target list omitted the structure inside the cave.

The master has no named interaction for this landmark. It has three altar pieces, a platform and a statue. The unnamed activator by the chest is a secret door. Treating it as an altar would create another false target.

The world cache now groups static mesh descriptions by cell and decodes only recently queried cells. A search can match a name across two adjacent models. The first meaningful word must match the destination itself. Disabled, deleted, parent-controlled and marker meshes are excluded. No quest stage, pointer to a quest objective or location exception is used. A SCENERY hit offers travel to a point, with no live activation reference. Explicit `path to scenery <description>` stays in the cell. Regular interior searches keep any actual local interaction first and still offer distant matches.

A synthetic master with a nearby structure and a remote namesake previously returned only the remote option. The regression also checks separate structures, live targets, cache reload, marker exclusion, failed local searches and travel without activation. Replaying the actual observations at decisions 128, 142, 144 and 155 now gives local paths. At 142 the path ends near [9542, 2684, 6206]. There is no route step to exit.

**Live verification.** Stopped `L5_terra_122` after 203 decisions. The game closed and its sandbox was removed. Terra resumed `L5_terra_122_t01277` without location-specific instructions, screenshots or quest markers in `L5_terra_124`. Decision 13 asked for `path to shrine` and 14 chose option 0, Shrine Platform. The player moved from [1910, 2037, 7480] to [3880, 3746, 6761] within the same cave and stopped for a [hostile scamp](contact.png).

Terra defeated that scamp on decision 18 with 33 HP left. Decision 21 deliberately selected the exit at 27 HP when another scamp pursued it. The [last retreat](retreat.png) ended in death on decision 29. No recovery or new checkpoint. The game closed and the sandbox was removed. The destination and first leg passed. Arrival and completion remain unverified.
