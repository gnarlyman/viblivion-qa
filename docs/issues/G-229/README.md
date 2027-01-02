# MS46Script dataSize zeroed in RAM when non-persistent goblin picks up GoblinHeadCrackedWood, stalling Goblin Trouble at stage 20 until reload

**Class:** Game Issue (`viblivion`, also Retail `1.2.0416`) — **Confirmed Vanilla `1.2.0416` Parity / Original Oblivion Engine Bug** (no `viblivion` regression).

**Seen:** `vanilla_new_good_066` (`raw_incident #720`), quest `MS46` ("Goblin Trouble", `0x00007B2E`), Cracked Wood Cave (`0x0002FE34`).

## Summary
When a non-persistent actor (`Bloody Hand Goblin` `0x00084AFB`, ESM flags `0x00000000`) picks up the persistent quest item `GoblinHeadCrackedWood` (`0x0002FEC4`, `Goblin Totem Staff` base `0x000AA01F`, script `GoblinHeadScript` `0x0002D59B`, ESM flags `0x00000400`), the item loses its `EXTRA_SCRIPT` (`0x12`) without receiving a back-pointer `EXTRA_REFERENCE_POINTER` (`0x22`). On the next 5-second `TES::RunScripts()` tick, `MS46Script` (`0x000319C6`) fails to resolve `goblinheadCrackedWood.playerhasme`, and `ScriptRunner::EvaluateLine` permanently zeroes `MS46Script->m_header.dataSize = 0` in RAM for the rest of the process.

Later killing `GoblinShamanARef` (`0x00031537`) sets `MS46.shamanDead = 1.0` properly, and Mirisa acknowledges the kill (via `GetDeadCount(0x00031534) > 0`), but `MS46` cannot advance to stage `30` until the process restarts and reloads `MS46Script` (`dataSize = 242`) from `Oblivion.esm`.

## Evidence from `.ess` Saves (`vanilla_new_good_066`)
- **`vanilla_new_good_066_t17117` (before pickup):**
  - `CR 0x2fec4` (`flags=0x4400003d`, `form_flags=0x4040b`): still has `EXTRA_SCRIPT` (`0x12`, `GoblinHeadScript`, vars `{3: 1.0, 1: 1.0}`).
  - `CR 0x7b2e` (`MS46`): `ucFlags=0x01`, stage `20`, vars `{}`.
- **`vanilla_new_good_066_t19670` (after pickup by `0x00084AFB`):**
  - `CR 0x2fec4` (`flags=0x4400003d`, `form_flags=0x4042b` `FORM_DELETED`): `EXTRA_SCRIPT` (`0x12`) is gone, and `EXTRA_REFERENCE_POINTER` (`0x22`) is absent (only `0x53 -> 0x2fe35` remains).
  - `CR 0x84afb` (`type=51`, `flags=0xe40004c`): contains `0x22 -> iref 0x1b37` (`0x0002FEC4`).
- **`vanilla_new_good_066_t19904`..`t22684` (after `ev[411]` killed `0x00031537`):**
  - `CR 0x7b2e` (`MS46`): `ucFlags=0x01`, stage `20`, `vars={2: 1.0}` (`shamanDead = 1.0` written by `GoblinTribeShamanASCRIPT` `0x000E78E4` `begin OnDeath`).
  - Mirisa's `INFO 0x0002F478` fired because it checks `GetDeadCount(0x00031534) > 0` (`stage != 30`).
  - Barthel Gernand's `INFO 0x0002F810` requires `GetStageDone(MS46, 30) == 1`, so he stayed on `INFO 0x000319D0` / `0x0002F476` ("Have you made any progress?").

## Root Cause & Retail `1.2.0416` Parity
All four involved functions in `viblivion` match Retail `Oblivion.unpacked.exe` (`1.2.0416`):
1. `TESObjectREFR::AddReferenceItem` (`PC 1.2.1 0x004DDC40`, `src/TESShared/TESObjectREFR.cpp:3963-3976`) calls `InventoryChanges::AddItem` (`src/TESShared/InventoryChanges.cpp:5386-5415`), whose `CopyListForContainer(..., false)` moves `EXTRA_SCRIPT` (`0x12`) off `0x0002FEC4` onto `0x00084AFB`'s `ItemChange`.
2. `apObject->m_Extra.SetReferencePointer(this)` calls `ExtraDataList::SetReferencePointer` (`PC 1.2.1 0x0041FA40`, `src/TESShared/ExtraDataList.cpp:3147-3157`), which checks `if (pSaveLoadGame->GetLoading() || !apRef || apRef->GetRefPersists())`. Because `0x00084AFB` is non-persistent, the back-pointer is silently dropped (preventing dangling `TESObjectREFR*` pointers after cell detach).
3. On the next `TES::RunScripts()` tick, `MS46Script` (`0x000319C6`) evaluates `if goblinheadCrackedWood.playerhasme == 1 && headStolen == 0`. `Script::GetValue` (`PC 1.2.1 0x004FAB20`, `src/TESShared/TESScript.cpp:1325-1337`) finds `pScriptLocals == NULL` and returns `false`, causing `CExpression::Eval` (`PC 1.2.1 0x004F3620`, `src/TESShared/Expression.cpp:912-917`) to set `ERROR_EXPRESSION_SYNTAX`.
4. `ScriptRunner::EvaluateLine` (`PC 1.2.1 0x00516FA0`, `mov dword ptr [ebp+0x20], 0` at `0x00516FAE`, `src/TESShared/TESScriptRunManager.cpp:539`) zeroes `apScript->GetHeader()->dataSize = 0` in RAM for the rest of the session.

Unofficial Oblivion Patch v3.5.5 only patches `GoblinHeadScript` (`0x0002D59B`) floor collision and does not fix this engine behavior. Because `viblivion` matches Retail `1.2.0416` byte-for-byte here, no `viblivion` parity change is proposed.

## Recovery on Reload
`MS46.shamanDead = 1.0` is persisted in the save (`CR 0x7b2e`). Launching a new process (`vanilla_new_good_067`) reloads `MS46Script` fresh (`dataSize = 242`) from `Oblivion.esm`; its first block (`if shamanDead == 1`) immediately executes `setstage ms46 30` and `set shamanDead to 2` before evaluating `goblinheadCrackedWood.playerhasme`.

## Standalone Reproduction Steps (`Oblivion64.exe` only)
Works from any save or new game:
<details>
<summary>Repro script: <code>ms46_nonpersistent_pickup.txt</code> (expand, click Copy, then press <code>Ctrl+V</code> in console or run <code>repro &lt;path&gt;</code>)</summary>

```text
@repro
cmd setstage MS46 10
cmd setstage MS46 20
cmd coc CrackedWoodCave
wait 120
cmd prid 0002FEC4
cmd activate 00084AFB 1
wait 360
cmd prid 00031537
cmd kill
wait 360
cmd getstage MS46
cmd show MS46.shamanDead
```

</details>

- **Broken behavior:** `getstage MS46` remains `20` even though `MS46.shamanDead` is `1` and Mirisa reacts to the shaman's death.
- **After saving and restarting the game:** `MS46` advances to stage `30` on the first `MS46Script` tick.
