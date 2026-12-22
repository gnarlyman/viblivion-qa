# S-171: LowProcess::CheckforNewPackage & LowProcess::Update dereference null pCurrentPackage on package expiry

| Field | Value |
|---|---|
| **ID** | `S-171` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `LowProcess::CheckforNewPackage` (`src/Oblivion/AI/LowProcess.cpp:2690-2726`, also inherited by `MiddleLowProcess`), when an unloaded actor finishes a non-created package (`ppack != nullptr`, `!ppack->GetIsCreated()`, `bDone == true`, `bflag == true`), `SetCurrentPackage(apActor)` assigns `this->pCurrentPackage = apActor->GetPackage()`, which legitimately becomes `nullptr` whenever no package in `AIPackList` matches the new schedule/quest state (`TESAIForm.cpp:290-311`). Line `2691` (`if (!ppack || ppack == this->pCurrentPackage)`) evaluates `false`, lines `2714` and `2722` skip via explicit `if (this->pCurrentPackage && ...)` guards, and line `2725` unconditionally calls `this->pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f)` on `nullptr` (`LowProcess::Update` at `LowProcess.cpp:3425` also dereferences `pCurrentPackage->GetPackageTarget()` without a null check when `CheckforNewPackage` returns `true`).

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/LowProcess.cpp:3419`):** `LowProcess::Update` (or `MiddleLowProcess::Update` at `MiddleLowProcess.cpp:258`) ticks an unloaded actor whose non-created package `P` finishes (`bDone == true`, `bflag == true`).
- **T1 (`src/Oblivion/AI/LowProcess.cpp:2690, 3768-3771`):** `SetCurrentPackage(apActor)` sets `this->pCurrentPackage = nullptr` via `TESAIForm::GetCurrentPackage` (`src/TESShared/TESAIForm.cpp:290-311`).
- **T2 (`src/Oblivion/AI/LowProcess.cpp:2691-2724`):** `!ppack || ppack == this->pCurrentPackage` is `false`; `!bflag` is `false`; guarded blocks at `:2714` and `:2722` skip.
- **T3 (`src/Oblivion/AI/LowProcess.cpp:2725, 3425`):** `this->pCurrentPackage->IsActorAtLocation(...)` faults with `0xC0000005` (`LowProcess::Update:3425` likewise faults on `pCurrentPackage->GetPackageTarget()`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `.esp` placing an NPC in an unloaded interior cell with a single scheduled `Wander` package active `08:00–12:00` and no fallback package.
- **Repro:** Load an exterior cell (`coc AnvilBay`), run `set gamehour to 9`, wait 5s for low-process AI ticks, then run `set gamehour to 14`.
- **Pass/Fail Oracle:** Confirm `0xC0000005` null dereference at `LowProcess::CheckforNewPackage` (`:2725`) / `LowProcess::Update` (`:3425`); falsified if 10/10 package expirations complete cleanly without faulting.

## Proposed Fix & Ripple Surface
- Guard `if (this->pCurrentPackage && this->pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f))` at `LowProcess.cpp:2725`, guard `PackageTarget* ptarget = pCurrentPackage ? pCurrentPackage->GetPackageTarget() : 0;` at `LowProcess.cpp:3425`, and zero `this->pCurrentPackage = 0;` right after `delete ppack;` at `LowProcess.cpp:2687`.
- Audit `MiddleHighProcess::CheckforNewPackage` (`MiddleHighProcess.cpp:2634`) and `HighProcess::CheckforNewPackage` (`HighProcess.cpp:1680`) for parity.

- **Audit Unit / Packet:** `AU-1C-5-1` / `PKT-w81c5bl-06` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
