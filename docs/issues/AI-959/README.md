# Most game tables read only the main file and miss what the plugins add

**AI Play / game data.** Root of AI-957, found while following raw incidents #82 and #84.

`session.py` loads about 40 tables with `X.load(esm)`. Most of them read `Oblivion.esm` alone, through
`esm_names.group_records`. The careers play with ten official plugins active. These add, next to the main file:

| Kind | New | Kind | New |
| :-- | --: | :-- | --: |
| Armor, clothing, weapons, ammunition | 236 | People and creatures | 240 |
| Books and scrolls | 362 | Spells and enchantments | 329 |
| Containers and leveled lists | 165 | Scripts | 617 |
| Quests | 24 | Topics | 288 |

Another 110 records of the main file are changed by them.

**Seen so far:** the relic boots counted as bare feet and were swapped out (AI-957, fixed for `apparel`). Their weight
is still unknown to `commerce.weights`, so what to drop when overloaded is decided without them.

**Already on all files:** names, world, paths, collision, `levers`, `quest_spots`, `apparel`, `ItemCatalog`.

**Proposed:** one reader in `esm_names` with the signature of `group_records`, over all active files, with the form
IDs inside the records turned into runtime ones. The tables then change by two lines each. Three rounds: goods and
gear first, then people and creatures, then quests and talk.

**Mind:** `advancement.py` is one of the files the history caches hang on. Changing it makes every character read
its whole history again (10 minutes or more), so it goes last and on its own.

## Round 2 - Actors and combat

[PR #257](https://github.com/gnarlyman/viblivion-qa/pull/257) merged at `e717cbd2`. The eight actor and combat
readers and session eye height now follow active files. No advancement or cache version changes.

All 17 master-only tables matched the old dump. Ten official add-ons contributed 240 actors,
78 creature measurements, 79 outlaws, 19 leveled enemies, 5 normal-weapon immunities and 23
poison immunities. No keys disappeared. Of 18 actor overrides, 17 reordered spells or inventory
and Knights of the Nine replaced Bruce's inventory.

538 targeted tests passed before merge. The merged checkout passed 65 tests including both
worktree-only shim failures. Replay passed 32 cases and 4 controls. Offline verification only.
