# G-156 · Crash while saving, in `ExtraDataList::GetSaveSize`, at a Skingrad door

**Game Issue (`viblivion`) / Save / Stability** · Open · seen once · found 2026-12-20 by dump triage

## Evidence

- AI session `E:\ViblivionQA\ai_sessions\20261219_230557_75bb` (DeepSeek, build 323 = `main` + #115 `971ad24`).
  The agent was going through the Skingrad gate to the West Weald when the game crashed.
- Dump: `20261219_230557_75bb\crash\Oblivion64.exe.15568.dmp` (1.59 GB). PDB GUID and code bytes match build 323.
- Access violation at rva `0xbceb80`. That address is RTTI data (`NiTLargeArray<TESForm*>` complete object locator), so the
  game called a bad virtual-function pointer. Stack, from [`stack.txt`](stack.txt):
  - `TESSaveLoadGame::SaveGameData` (TESSaveLoadGame.cpp:545)
  - → `ExtraDataList::SaveGame+0x12dc` (ExtraDataList.cpp:1198)
  - → `ExtraDataList::GetSaveSize+0x203` (line 593)
  - → `GetSaveSize+0x57` (line 492)
  - → the call into the bad pointer.
- Registers: the object is a created form `0xFF00269B` that still has the base `TESForm` vtable. The save called a virtual
  on a form being destroyed or already freed (inferred).

## Earlier "no dump" note

G-154 said this crash had no dump. It had one: the session had already moved it into its `crash\` folder.

## Next

- Find what `0xFF00269B` was. Check the session log for the last save, the gate transition and any spawned or dropped items.
- Repro: save repeatedly while crossing the Skingrad west gate, or while created forms are being deleted.

## Repro attempt · 2026-12-20

- Cause read from the session: the dump's bad call is on an `ExtraPackage`'s created package `0xFF00269B` (`ppackage->pPack->GetSaveSize()`, ExtraDataList.cpp:593). The session's last autosave already holds an NPC ref `000294A7` (base `000294A6`, west of the Skingrad gate) whose extra data carries that package. The agent had been over-encumbered, quicksaving and autosaving every turn; the crash came on the autosave of the door activation (turn 168).
- Scenario: [`s_g156_gate_save_loop`](../../../scenarios/scripts/s_g156_gate_save_loop.txt). Loads that autosave (staged as weye.ess in a scratch folder via `--ini 'General:SLocalSavePath=..\..\<scratch>\Saves\'`; a console `load` with a `..\` path gives "The save game is corrupt"), activates gate door `00007DE0` from the console, then runs 20 saves with the game running between them.
- **Not reproduced: 0 of 10.** Build 323 `review115-971ad24775` (the crash build): V#13571, 13573, 13574, 13575 all ok. Build 337 `g56-main-515fed2` (= `origin/main` `515fed2`): V#13568, 13572, 13576, 13577, 13578, 13579 ok. Each run logged 20 "Game Saved" and ended with a screenshot outside the gate at night.
- Limits: a reloaded save recreates the package alive, so the freed package of the live session is not recreated. The trigger that frees a created package while its actor still holds it is unknown (candidates: a created alarm, dialogue or combat package that is removed when the actor changes process level at a cell change). No dump of the live heap was analysed.
- Verdict: **not in 10; unverified.** Next: find which created package type `0xFF00269B` was (dump heap, or log package creation and removal), then force that path.

## Deep dive · 2026-12-20 (dump forensics, probe build 342)

**Package identity (certain).** `0xFF00269B` is a created FOLLOW package (procedure 6, FOLLOW_WITH_ESCORT; flags 0x1006) made by `LowProcess::CreateFollowforEscort` (LowProcess.cpp:1808) for Uuras the Shepherd's ram: ref `000294A7` is the creature `UurasSheepRam` (base `000294A6`), not an NPC. Its stale PackageTarget still points at Uuras (`00028E83`). Its source is Uuras's escort `UurastheShepherdToHighPasture` (`00029331`, 08:00, target the ram).
- Freed (certain): the LFH header of the package block is free (0x80), and so are the headers of its location and target blocks. ~TESPackage ran: the vtable is TESForm's and created bit 0x800 is cleared. In the whole dump, the only pointer to it is the ram's ExtraPackage. The ram's HighProcess runs `000290A7`, and Uuras runs `000389A4`. All other threads are idle.
- The last good autosave (20:36) stores `FF00269B` twice in the ram's record: as its ExtraPackage and as its process current package. So in the live game they were the same object.

**Deletion path (certain for the path, inferred for this crash).** A cell respawn runs `TESObjectCELL::HandleExpiredReferences` (TESObjectCELL.cpp:5386), which calls `Actor::Resurrect` (Actor.cpp:10550-10551).
- Resurrect first calls `g_processManager.RemoveReference(this)`, then `delete pCurrentProcess`.
- `~LowProcess` (LowProcess.cpp:3709) then deletes the created `pCurrentPackage`.
- `~TESPackage` (Package.cpp:339) calls `ProcessLists::NullOutActorsPackage` (ProcessLists.cpp:779-823). That function clears ExtraPackage only for actors that are in a process list, and the ram has just been taken out. The ram's ExtraPackage is left dangling.
- The next save calls `ExtraDataList::GetSaveSize` → `pPack->GetSaveSize()` (ExtraDataList.cpp:593) and crashes.
- The probe build logged this exact stack on the ram in every run: Resurrect ← HandleExpiredReferences ← AttachModels. It came from the gate door (`TESObjectDOOR::Activate`, V#13589) and from `player.moveto` (V#13588, 13609, 13622).
- After a reload, the ExtraPackage and the process package are two separate objects (probe: SETEXTRA object ≠ deleted object). So Resurrect frees only the process copy, and no reload repro can crash. That is why V#13568-13579 passed.
- That reload+Resurrect leak, where the ExtraPackage keeps a live copy while the ram runs `000290A7`, matches the "split" build-135 saves found by the save scan.

**How the shared state forms (inferred).** CreateFollowforEscort (LowProcess.cpp:1852-1855) stores the follower's current package in its ExtraPackage. SetPackageExtra (ExtraDataList.cpp:3170) allows a created FOLLOW package there. When the escort start runs again while the ram already follows (likely during the agent's 16 h wait, turns 150-161, one-hour processing), ExtraPackage and current are the same object. PutCreatedPackage then deletes the new copy (Actor.cpp:1588-1596).

**Repro.**
- Probe build 342 (`901da42`, fork-only commit on `971ad24`) logs created-package deletes and any ExtraPackage left pointing at a freed package.
- Live attempts (V#13609 `evp` ×2; V#13622 two 1 h waits): the respawn delete ran, but the shared state never formed. 0 DANGLING, 0 crashes.
- Guard heap on build 323 (V#13581, 13596): ok.
- `--guard-heap 1` is the page heap: MemoryHeap.cpp:653 turns it on only for "1", and it faults on the first touch of a freed block.
  `--guard-heap 2` is a different mode (MemoryHeap.cpp:730-751): canaries, a poisoned quarantine of freed blocks, and allocation
  stacks written to `GuardHeap.log`. It does not fault on a read of freed memory. The worker's earlier note that "2 does nothing"
  was wrong. G-56's runs, which use mode 2, stay valid.
- Verdict (first pass): path identified; 0 of 4 live runs crashed. See the follow-up below, which reproduced it.

**Live repro · 2026-12-20, follow-up (REPRODUCED on probe 342 and `main` 337).** Scenario `s_g156_inn_evp_first` (scratch DB row, uncommitted).
- Steps: load the G-156 20:36 autosave; `set gamehour to 7.9`; `coc SkingradWestWealdInn`; `set timescale to 600` for about 10 s, passing 08:00; `prid 00028E83` + `evp`, twice; `setgs iHoursToRespawnCell 1`; `set gamehour to 11`; `player.moveto 000294A7`; `save`.
- Probe log (V#13627 and V#13632):
  1. `SETEXTRA` from `LowProcess::CreateFollowforEscort` (LowProcess.cpp:1855) ← `LowProcess::Update` case 17 (LowProcess.cpp:3545). The ram's own running copy of FF00269B goes into its ExtraPackage: the **shared state**.
  2. `DELFOLLOW` of the new copy (FF0027FB/FC) in `PutCreatedPackage` (Actor.cpp:1595).
  3. On moveto, `DANGLING`: Resurrect → `~LowProcess` (LowProcess.cpp:3709) frees FF00269B while the ram's ExtraPackage still points at it.
- Results:

  | Run | Build | Guard heap | Result |
  |---|---|---|---|
  | V#13627 | 342 | 1 | AV in `ProcessLists::UpdateHighList` (ProcessLists.cpp:3890): Uuras walks his ExtraFollower list and reads the ram's freed ExtraPackage (fault address = freed package +0x30). The dump took longer than the timeout, so the run shows `timeout`. |
  | V#13628 | 337 | 1 | Same AV (ProcessLists.cpp:3911 on `main`). |
  | V#13632 | 342 | 0 | AV at the first `save`, in `ExtraDataList::GetSaveSize`: the G-156 signature. Execution jumps through the freed package's vtable into `.rdata`. |
  | V#13633 | 337 | 0 | Same as V#13632. |

  Dumps are in `E:\ViblivionQA\dumps\`: `Oblivion64.exe.24568.dmp` (13627, 9.5 GB), `.4148` (13628, 9.5 GB), `.26364` (13632, 1.4 GB) and `.27144` (13633, 1.4 GB).
- Did not form the shared state, with no `evp` and time passed with timescale only, so 0 SETEXTRA from CreateFollowforEscort: V#13623/13625 (337) and V#13624/13626 (342), all ok.
- **Correction to the inferred step:** the inn wait is not the trigger. The trigger is the escort leader re-running procedure step 17 (CreateFollowforEscort) while the follower **already** runs a created FOLLOW. Line 1852-1855 then stores that running package in the follower's ExtraPackage. `evp` on Uuras does it at once; the agent's long wait probably did it through a package re-pick. Any later respawn of the follower (Resurrect) then leaves the pointer dangling.
- Standalone steps (only `Oblivion64.exe`, **unverified**; the verified runs start from the session save, where the ram already runs FF00269B):
  ```
  set gamehour to 7.9
  coc SkingradWestWealdInn
  ```
  Wait (T) 1 hour, so Uuras's 08:00 escort gives the ram its first created follow. Then:
  ```
  prid 00028E83
  evp
  setgs iHoursToRespawnCell 1
  ```
  Wait 2 hours, then `player.moveto 000294A7` and `save`. Expected: a crash (in the save, or in the process update).

**Fix verification · 2026-12-20 (passed).** Fork PR [gnarlyman/viblivion#41](https://github.com/gnarlyman/viblivion/pull/41) `3883442`, build 344 `g156-resurrect-3883442`: `Actor::Resurrect` calls `RemovePackageExtra()` when the created current package == ExtraPackage.
- `s_g156_inn_evp_first`, same inputs as V#13627-13633, fresh save slots:

  | Run | Guard heap | Result |
  |---|---|---|
  | V#13640 | 1 | exit 0, 7 saves |
  | V#13641 | 1 | exit 0, 7 saves |
  | V#13643 | 0 | exit 0, 7 saves (about 1.6 MB) |
  | V#13644 | 0 | exit 0, 7 saves (about 1.6 MB) |

  The page heap catches no freed read. Before the fix, both builds crashed 4 of 4: V#13628 / V#13633 on `main`, V#13627 / V#13632 on probe 342.
- The V#13633 crash save is truncated at exactly 917504 bytes, the same size as the original G-156 crash save.
- Saves (save scan `pkgscan.work`): the input save has `FF00269B` as both the ExtraPackage and the process package of ram `000294A7`. After the fix, the ram holds no created package in g156i_0 or g156i_5.
- The V#13627 path is closed by the same change. `UpdateHighList` (ProcessLists.cpp:3886-3890) takes `pact->GetExtra()->GetPackageExtra()` of each follower, which is the ram's ExtraPackage, and prefers it over the process package. The new process has no stale package. No extra change needed.

**Proposed fix.** In `Actor::Resurrect`, before `delete pCurrentProcess`, drop an ExtraPackage that holds a created package (`pDataHandler->IsFormIDCreated(m_Extra.GetPackageExtra()->GetFormID())`) with `m_Extra.RemovePackageExtra()`. A respawn resets AI anyway. A broader option: `~LowProcess` clears its own actor's ExtraPackage when it deletes that same package. The logic matches vanilla, so this is likely a latent vanilla bug (inferred). A source-side guard also works: in `CreateFollowforEscort` (LowProcess.cpp:1852), skip `SetPackageExtra` when the current package is created (`IsFormIDCreated`), so ExtraPackage never aliases a process-owned package. The fix is not yet tested; re-run `s_g156_inn_evp_first` with `--guard-heap 1` to verify it.
