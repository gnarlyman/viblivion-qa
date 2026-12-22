# S-188: ProcessLists::MoveActorsToJailMarker & Actor::WaitforPlayerAtJailMarker Unchecked Null Horse AI Process and Unlinked Jail-Door Teleport Dereferences

| Field | Value |
|---|---|
| **ID** | `S-188` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
During jail entry and jail exit, `ProcessLists::MoveActorsToJailMarker` (`src/Oblivion/AI/ProcessLists.cpp:3340, 3375`) and `Actor::WaitforPlayerAtJailMarker` (`src/Oblivion/AI/Actor.cpp:11555-11556`) dereference nullable pointers without guards:
1. On jail exit (`apDoor == nullptr`), line 3340 calls `pPlayer->pLastRiddenHorse->GetCurrentAIProcess()->SetProcedureIndexRunning(0)` without checking `GetCurrentAIProcess() != nullptr`. While `TESObjectREFR::Disable()` (`TESObjectREFR.cpp:6067`) clears `pPlayer->pLastRiddenHorse`, `SetDelete(true)` / `FORM_Deleted` overrides on a persistent horse delete `pCurrentProcess` (`nullptr`) while leaving the allocated `Actor*` in `pLastRiddenHorse`.
2. Both `MoveActorsToJailMarker` (`:3375`) and `WaitforPlayerAtJailMarker` (`:11555-11556`) evaluate `GetTeleport()->GetLinkedDoor()->GetTeleport()` before checking `if (ptel)` (`:3376`, `:11557`), even though `PlayerCharacter::AddJailMarker` (`PlayerCharacter.cpp:3441`) and callers (`:3456, :6779, :7788, :8220`) never validate `GetLinkedDoor() != nullptr`.

## Chronological Witness (`T0..Tk`)
- **T0 (`PlayerCharacter.cpp:3439-3448`):** `AddJailMarker` registers a modded/unlinked `PrisonMarker` (or one whose linked interior door `.esp` was later removed) with `GetTeleport() != nullptr` and `GetLinkedDoor() == nullptr` (or a persistent `pLastRiddenHorse` has `pCurrentProcess` cleared by `SetDelete` / `FORM_Deleted`).
- **T1 (`PlayerCharacter.cpp:8222, 7788, 3456`):** Player enters or finishes serving jail time, calling `g_processManager.MoveActorsToJailMarker(...)`.
- **T2 (`Actor.cpp:11555-11556` / `ProcessLists.cpp:3340, 3375`):** `pInsideprison->GetTeleport()`, `apMarkercheck->GetTeleport()->GetLinkedDoor()->GetTeleport()`, or `GetCurrentAIProcess()->SetProcedureIndexRunning(0)` dereferences `nullptr` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `.esp` fixture (Path A: exterior `PrisonMarker` with null `XTEL` linked door + following NPC; Path B: `FORM_Deleted` override on previously ridden persistent horse `00032BF5`).
- **Steps:** In `Oblivion64.exe`, `coc` to the fixture cell (or load the horse save), run `player.setcrimegold 100`, submit to a guard (**Go to Jail**), and activate the jail bedroll to serve the sentence.
- **Oracle:** Confirm `0xC0000005` at `Actor.cpp:11556` / `ProcessLists.cpp:3375` (Path A) and `ProcessLists.cpp:3340` (Path B); falsified if jail entry/exit succeeds cleanly across 10/10 runs.

## Proposed Fix & Ripple Surface
- Guard `if (BaseProcess* pProc = pPlayer->pLastRiddenHorse->GetCurrentAIProcess()) pProc->SetProcedureIndexRunning(0);` at `ProcessLists.cpp:3340`.
- Guard each hop (`DoorTeleportData* pMarkerTel = ...->GetTeleport()`, `TESObjectREFR* pLinked = pMarkerTel ? pMarkerTel->GetLinkedDoor() : nullptr`) at both `ProcessLists.cpp:3375` and horizontal sibling `Actor::WaitforPlayerAtJailMarker` (`Actor.cpp:11555-11556`), and consider rejecting unlinked markers in `PlayerCharacter::AddJailMarker` (`PlayerCharacter.cpp:3441`).

- **Audit Unit / Packet:** `AU-1C-5-3` / `PKT-w81c5pl-10` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
