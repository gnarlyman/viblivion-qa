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
