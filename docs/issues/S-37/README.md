# S-37: `LipTask::Finish` Mutates `pActor->GetCurrentAIProcess()` Unlocked on `IOManager` Worker Thread and Orphans Duplicate `LipTask` Entries

| Field | Value |
|---|---|
| **ID** | `S-37` |
| **Domain** | Game Issue (`viblivion`) / Concurrency & Raw Pointer Lifetime |
| **Rule / Axes** | `PB-008` (`CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 verification** |

## Summary & Static Proof
When `bBackgroundLoadLipFiles` is enabled, `BSTaskManager::FinishTask` (`IOManager.cpp:157`) runs `LipTask::Finish()` (`LipSyncBackgroundManager.cpp:293-304`) directly on `IOManager` worker thread `pThreads[0]`, reading `pActor->GetCurrentAIProcess()` four times without synchronization (`lines 295, 297, 298, 300`). On the Main Thread, `TESObjectREFR::Disable` (`TESObjectREFR.cpp:6088-6089`) and `Actor::MovetoLow/MiddleLow/MiddleHigh` / `MobileObject::MovetoHigh` delete `pCurrentProcess` before updating the pointer without calling `CancelLipFile` (which `Character::EndDialogue` only runs for package type `0x12`). In addition, `BuildLipSynicFile` (`LipSyncBackgroundManager.cpp:340-346`) ignores `LipMap.SetAt(..., false)` failure when a prior `LipTask` is still active, leaving the second `LipTask` untracked by `CancelLipFile` (`Actor*` UAF on `~Actor`), and `LipTask` lacks `~LipTask()`, leaking `pLipSynicAnim` on cancellation or process-less completion.

## Chronological Witness (`T0..Tk`)
- `T0` (`LipSyncBackgroundManager.cpp:340-345`): `BuildLipSynicFile` queues `LipTask` with raw `Actor* pActor`.
- `T1` (`LipSyncBackgroundManager.cpp:295`): `IOManager` thread passes `if (pActor->GetCurrentAIProcess())`.
- `T2` (`TESObjectREFR.cpp:6088` / `Actor.cpp:4591`): Main Thread executes `delete pCurrentProcess; pCurrentProcess = 0;`.
- `Tk` (`LipSyncBackgroundManager.cpp:297-300`): `IOManager` thread calls virtual `SetLipAnim` / `SetWaitingforLipFile` on freed `HighProcess*` or null `pCurrentProcess` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe --guard-heap 1`, execute `setini "bBackgroundLoadLipFiles:BackgroundLoad" 1`, trigger NPC `SayTo` greetings in `ICMarketDistrict01`, and rapidly `Disable`/`Enable` or delete+`pcb` speaking NPCs.
- **Confirming Oracle:** `0xC0000005` AV on `IOManager` thread in `LipTask::Finish`.

- **Audit Unit / Packet:** `AU-0-1-1` / `PKT-au011-01` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
