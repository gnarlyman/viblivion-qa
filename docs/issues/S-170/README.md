# S-170: LowProcess::ProcessCombat dereferences null GetCurrentAIProcess() on disabled targets and calls SetCurrentTarget() before null-checking ptarget

| Field | Value |
|---|---|
| **ID** | `S-170` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`LowProcess::ProcessCombat` (`src/Oblivion/AI/LowProcess.cpp:1248-1288`, inherited by `MiddleLowProcess`) has two unguarded null-pointer crash paths in its combat-round loop:
1. **Disabled combat target (`:1279`, `:1280`, `:1286`):** `TESObjectREFR::Disable()` (`TESObjectREFR.cpp:6088-6089`) deletes `B->pCurrentProcess` and sets `B->pCurrentProcess = nullptr` without killing `B` or scrubbing other actors' `LowProcess::pTarget` / `PackageTarget`. `LowProcess::PerformOneRoundofCombat` (`LowProcess.cpp:3316`) checks only `!ptarget || ptarget->IsDead(false)` (not `GetDisabled()`), so `A` stays in combat when `B` survives the round. `B->IsInCombat(1)` (`Actor.cpp:1329`) returns `false` when `!pCurrentProcess`, driving execution directly into virtual `ptarget->GetCurrentAIProcess()->EnterCombat(...)` on `nullptr` at `:1279` (and `ComputeLastTimeProcessed()` on `nullptr` at `:1286`).
2. **Null `ptarget` before guard (`:1275`):** Line `:1275` calls `ptarget->SetCurrentTarget(apActor)` (`Actor.cpp:2363-2367`, which reads `this->pCurrentProcess` without `if (this)`) one line *before* `if (ptarget && !ptarget->IsDead(0))` at `:1276`, faulting if a non-interrupt `kType_Combat` package leaves `IsInCombat(1) == true` with null or non-`Actor` `pTarget`.

## Chronological Witness (`T0..Tk`)
- **T0 (`LowProcess.cpp:1248-1259`):** Low-process Actor `A` is in `PTYPE_COMBAT_LOW` at melee range against high-HP Actor `B`.
- **T1 (`TESObjectREFR.cpp:6088-6089`):** `B.Disable` deletes `B->pCurrentProcess` and sets `B->pCurrentProcess = 0` while `B->IsDead(0) == false`.
- **T2 (`LowProcess.cpp:3316-3395`):** `PerformOneRoundofCombat(A, 4)` damages `B` without killing `B`; `A->IsInCombat(1)` stays `true`.
- **T3 (`LowProcess.cpp:1278-1279`):** `!B->IsInCombat(1)` is `true` (`B->pCurrentProcess == 0`), and `B->GetCurrentAIProcess()->EnterCombat(...)` faults on `nullptr` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. In `Oblivion64.exe --guard-heap 1`, `coc TestingHall`, place two actors adjacent, run `<RefB>.setav health 5000` and `<RefA>.StartCombat <RefB>`.
2. Run `coc AnvilExterior01` so both actors demote to `LowProcess`, execute `<RefB>.disable`, and wait 1 in-game hour.
3. **Oracle:** Confirm `0xC0000005` AV at `LowProcess::ProcessCombat` (`LowProcess.cpp:1279`) with `RCX == 0`; falsified if low-combat ticks cleanly terminate combat without faulting.

## Proposed Fix & Ripple Surface
- In `LowProcess::ProcessCombat` (`LowProcess.cpp:1274-1287`), move `ptarget->SetCurrentTarget(apActor)` inside `if (ptarget && !ptarget->IsDead(0) && !ptarget->GetDisabled() && ptarget->GetCurrentAIProcess())`, and guard `ptarget && ptarget->GetCurrentAIProcess()` before `:1286` `ComputeLastTimeProcessed()`.
- Also check `ptarget->GetDisabled()` in `LowProcess::PerformOneRoundofCombat` (`LowProcess.cpp:3316`) and `LowProcess::SetTargetForPackage` (`LowProcess.cpp:1734`).

- **Audit Unit / Packet:** `AU-1C-5-1` / `PKT-w81c5bl-05` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
