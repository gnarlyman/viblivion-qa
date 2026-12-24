# H-515: the order of a scenario's `plugins` list has no effect

**Status:** fixed in [QA #53](https://github.com/gnarlyman/viblivion-qa/pull/53), open. Part of the [Nexus mods design](../../specs/nexus_mods_spec.md).

The game orders plugins by file date, oldest first (`TESDataHandler.cpp:961` at `049b1832`). `Plugins.txt` and `sTestFile1..10` only switch them on. The sandbox kept each mod file's own date, so the list order in `scenarios/index.json` was ignored.

| `s_alivewaters_underwater_fish` | 1st | 2nd | 3rd |
|---|---|---|---|
| Listed | AliveWaters | Koi Addon | Slaughterfish Addon |
| By file date, used before the fix | Koi Addon (2007-05-15) | Slaughterfish Addon (2007-05-21) | AliveWaters (2007-05-23) |

With the old dates, the three mods also loaded before the game's own DLC plugins (load order stored in the saves of `R#14011` and `V#14033`). All three have only `Oblivion.esm` as master, so none fails to load. Records changed by more than one plugin come from the last one.

Both engines loaded the same order, so no comparison mixed two orders. The order still changes the result. Share of pixels off by more than 24, worst of 24 shots:

| Order | Compared | Worst shot |
|---|---|---|
| Date vs listed | `R#14011` vs `R#14029` | 1.04% |
| Date | `R#14011` vs `V#14036`, `V#14038` | 0.89% |
| Date | `R#14011` vs `V#14033` | 1.20% |
| Listed | `R#14029` vs `V#14030`, `V#14037`, `V#14039` | 0.00% |

## Fix

Mod plugins in the list are copied into the sandbox and dated in list order, after the game's own plugins. They were hard links before, so changing a date there would have changed the source file.

Result: `R#14029` loads AliveWaters, Koi Addon, Slaughterfish Addon, after the game's plugins. viblivion build 360 matches it in all 24 shots, in three runs.

## Open lead, not a harness problem

With the date order, something pushes the player while they stand still under water. The cause is probably a fish; this is not confirmed. Retail moves 0.6 units. viblivion moves 2 units (`V#14033`) or 89 (`V#14036`, `V#14038`). With the listed order nothing touches the player in either engine.

It could be a real difference in how creatures push the player, or only a different start of the same contact. `V#14036` and `V#14038` used an older SDL2 proxy than `V#14033`. To check, make a scenario in which a creature swims into a standing player.
