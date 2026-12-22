# S-165: HighProcess::ProcessActivate dereferences null peditorpack before null check during player dialogue pursuit

| Field | Value |
|---|---|
| **ID** | `S-165` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `HighProcess::ProcessActivate` (`src/Oblivion/AI/HighProcess.cpp:7043,7067-7076`), `peditorpack` (`apActor->GetExtra()->GetPackageExtra()`) is `nullptr` whenever an NPC entered `PTYPE_DIALOGUE` (`0x12`) without a prior `pCurrentPackage` (`Character::InitiateDialogue` at `Character.cpp:931-933` only writes `ExtraPackage` if `pCurrentPackage != nullptr`). When the player moves > 800 units away (`pPlayer->IsMoving()`), line `7070` calls `peditorpack->GetLocationCoord(apActor)` one line **before** line `7071` checks `if (peditorpack && fpackdist > 600.0f)`. `TESPackage::GetLocationCoord` (`Package.cpp:1003-1006`) immediately reads `this->pPackLoc`, crashing with `0xC0000005`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/Character.cpp:931-933`):** Packageless NPC (`pCurrentPackage == nullptr`) initiates `PTYPE_DIALOGUE` (`0x12`) toward `pPlayer` (`TalkingtoPC = true`), leaving `ExtraPackage` absent.
- **T1 (`src/Oblivion/AI/HighProcess.cpp:7067-7068`):** Player moves > 800 units away while `ProcessActivate` ticks.
- **T2 (`src/Oblivion/AI/HighProcess.cpp:7070`):** Calls `peditorpack->GetLocationCoord(apActor)` before `if (peditorpack && ...)` on line `7071`.
- **T3 (`src/TESShared/Package.cpp:1006`):** Reads `this->pPackLoc` from `nullptr` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Load `Oblivion64.exe` (`--guard-heap 1`) with a minimal `.esp` placing a 0-package NPC > 850 units from the player.
- Run `<npcRefID>.StartConversation player` in console, close console, and move away so `pPlayer->IsMoving() == true` at distance > 800.
- **Confirming Oracle:** `0xC0000005` AV at `Package.cpp:1006` called from `HighProcess.cpp:7070`.
- **Falsifying Oracle:** No crash across 10/10 runs.

## Proposed Fix & Ripple Surface
- Guard `if (peditorpack)` before calling `peditorpack->GetLocationCoord(apActor)` at `HighProcess.cpp:7070-7071`, and audit other `GetPackageExtra()` consumers across `HighProcess` and `MiddleHighProcess`.

- **Audit Unit / Packet:** `AU-1C-4-3` / `PKT-w81c4hpb-08` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
