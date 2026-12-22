# S-176: Null `pCurrentPackage` Dereference and `char[300]` Stack Overflow in `MiddleLowProcess::Update` / `MiddleHighProcess::Update`

| Field | Value |
|---|---|
| **ID** | `S-176` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`, `BUFFER_ARITHMETIC`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` (distinct from `S-116` `PackageTypeNames` OOB index and `G-188` `PrintActorInfo`) |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
When an actor remains selected as the console reference (`Interface::GetTargetREFR() == apActor`), procedure trace blocks in `MiddleLowProcess::Update` and `MiddleHighProcess::Update` suffer three defects:
1. `MiddleLowProcess.cpp:458-463` calls `apActor->EndInterruptPackage()`, which zeroes `pCurrentProcess->pCurrentPackage = 0` (`Actor.cpp:7994`) whenever `!m_Extra.GetPackageExtra()`, and immediately dereferences `pCurrentPackage->GetPackType()` at `:462`.
2. `MiddleHighProcess.cpp:5181-5187` dispatches procedures on `pPack = GetPackageThatIsRunning()` (which returns `pRunOncePackage` when `this->pCurrentPackage == nullptr`, cleaned up at `:5345-5349`), yet `:5293` and `:5337` dereference `this->pCurrentPackage->GetPackType()` instead of `pPack->GetPackType()`.
3. All five trace sites (`MiddleLowProcess.cpp:393,401,463`; `MiddleHighProcess.cpp:5293,5337`) use unbounded `sprintf` of `apActor->GetFullName()` into `char[300]` stack buffers (`MiddleHighProcess.cpp:5154-5155`).

## Chronological Witness (`T0..Tk`)
- **T0 (`MiddleLowProcess.cpp:459` / `MiddleHighProcess.cpp:5181`):** Targeted actor finishes a created interrupt package (zeroing `pCurrentPackage` in `Actor.cpp:7994`) or runs `pRunOncePackage` with `pCurrentPackage == nullptr`.
- **T1 (`MiddleLowProcess.cpp:462` / `MiddleHighProcess.cpp:5293,5337`):** `Interface::GetTargetREFR() == apActor` holds; `pCurrentPackage->GetPackType()` dereferences `nullptr` (`0xC0000005`).
- **T2 (`MiddleLowProcess.cpp:393,401,463` / `MiddleHighProcess.cpp:5293,5337`):** On non-null packages, `>= 300`-char `GetFullName()` (via modded `FULL` or integrated x64 OBSE `SetName`) overflows `char[300]` (`0xC0000409`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1`, run `coc TestingHall`, spawn a packageless actor (`player.PlaceAtMe 00023F8A 1`), select it via `prid <refID>`, trigger a get-up `pRunOncePackage` (`<refID>.PushActorAway <refID> 15`), and close console.
2. Oracle: Confirm `0xC0000005` at `MiddleHighProcess.cpp:5337` (or `:462` in `MiddleLowProcess`), and `0xC0000409` when `GetFullName()` exceeds 300 bytes.

## Proposed Fix & Ripple Surface
- Guard `pPack` / `pCurrentPackage` non-null (using `pPack->GetPackType()` in `MiddleHighProcess::Update`), clamp `PackageTypeNames` lookup (`S-116`), replace `sprintf` with `snprintf(..., sizeof(buf), ...)`, and audit siblings in `LowProcess.cpp:3579,3587,3664` and `HighProcess.cpp:8455`.

- **Audit Unit / Packet:** `AU-1C-5-2` / `PKT-w81c5mh-04` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Cross-Reference:** Consolidated with `PKT-w81c5bl-02` (`LowProcess::Update:3664`, `MiddleLowProcess::Update:462`) and `PKT-w81c4hpb-05` (`HighProcess::Update:8455`) — all 4 AI process tiers' console-target `Update` null `pCurrentPackage->GetPackType()` dereferences.
