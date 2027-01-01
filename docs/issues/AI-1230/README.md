# Arena exit loop, forbidden corpse double-loot, false 160-step standstill evictions, Fort Irony chest routing, and sheer-wall climb guard

## Classification
**AI Play Issue (`viblivion-qa`)**

## Evidence (`vanilla_new_knight_056`)
1. **False 160-decision standstill eviction mid-Arena & mid-dungeon (`commitment.jsonl` turns `157`, `293`, `631`, `791`):**
   - `The Arena` (`0001E72A`) keeps its stage-10 journal entry across all 21 matches until Grand Champion (stage 30), while matches advance `ArenaAnnouncer` and Arena faction rank. `Visits._count` forcibly closed `The Arena` at turns 157 (24h), 293 (48h), and 631 (96h), triggering switches to `A Venerable Vintage`.
   - `A Venerable Vintage` likewise updates its journal only on bottle 6 of 6. At turn 791 (right after entering Fort Magia `00015E1D`, fighting past Skeletons/Wraiths/Slaughterfish, and surfacing for air before `Old Wooden Door to Fort Magia Memorials` `0003DFED`), `791 - 631 = 160` triggered `standstill`, destroying the active expedition and forcing `Surface and leave Fort Magia` (`ev[798-801]`).
2. **Arena Bloodworks exit-door loop (`00091B75`, `events 90-650`):**
   - `ArenaBlueDoorOutsideScript` (`00024FF0`) pops `"You may not exit the Arena until you have slain your opponent!"` and calls `Lock 100` while `Arena.FightOver == 0`, then `Unlock` + `Activate` once won.
   - Because `00091B75` is in `door_latches`, `opens_by_use` ignored `Lock 100` when no hostile was within 1500 units. `onward.py:797` / `893` mistook clicking `"Ok"` on the refusal notice for `"the door opens"`, and `told.refusal()` waited for `times >= 2` while omitting refused doors from `shut_doors()`.
3. **Unlootable Arena combatant corpses & always trying twice:**
   - All 21 Arena combatants (`ArenaCombatant*` scripts `0002A2B8`, `00029239`, `0002B6E7`, `0002B6E8`, `00022CA2`, `00022CA3`, `00022CA4`) pop `"Arena combatants may not loot the corpses of their fallen opponents!"` in `OnActivate` with no `Activate`/`SetStage`/`AddItem`/`AddSpell`.
   - `loot.py:1349-1350` retried `run.open()` unconditionally after any notice on dead `NPC_`/`CREA` (meant for Zahrasha's `SetStage`), then called `not_opened()` so refused corpses were not remembered as searched.
4. **Fort Irony chest exit (`ev[672-674]`):**
   - Inside Fort Irony (`00015E2C`), `survey "Shadowbanish Wine"` listed `Wooden Chest` (`0018D930`, `has="Shadowbanish Wine"`, `0` doors) at `i=0`, yet `onward._found()` matched loose `Shadowbanish Wine` `ALCH` bottles 14 km away in Battlehorn Castle Basement and Frostcrag Spire Vault (`doors: 3`) first and walked her right back outside.
5. **Sheer-wall climb jumps (`ev[680]`):**
   - Outdoors near `000065C8`, `climb.up()` spotted an elevated pathgrid edge behind a sheer wall within `NEAR = 350` units and jumped 4 times without checking `footing._surfaces` (`ground.way`).

## Planned Fix
- PR 1 (`src/vibqa/rt_play/**`): `_effective_silent` protecting active unfinished expeditions and multi-item/rank progress; `_refused_door_text` in `pilot._in_vain` and `moves._thing`; `no_loot` / `refused_corpses` suppression in `moves._thing`; plus `AI-1228` `pilot._is_there` / `"Buy a house in town"` / `has_any_home` / stage-10 DLC key guard.
- PR 2 (`src/vibqa/play/**`): `told.refused_doors` + `onward` notice check + `onward._found` local container preference; `loot.unlootable_actors` + single-try notice refusal; `revisits`/`visits` progress & untried-door guards; `climb.up` `ground.way` check; `housing._home_state` stage-10 guard.
