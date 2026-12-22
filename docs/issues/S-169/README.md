# S-169: LowProcess::ProcessEscort dereferences null pPack->GetPackageLocation() on locationless item-escort packages

| Field | Value |
|---|---|
| **ID** | `S-169` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` (adjacent `:2566` `DropObject` `plist` null deref tracked in `S-121`) |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `src/Oblivion/AI/LowProcess.cpp:2475-2568` (`LowProcess::ProcessEscort`), `TESPackage::IsActorAtLocation` (`Package.cpp:909-1014, 1521-1555`) explicitly supports `pPackLoc == nullptr` by falling back to the actor's package-start location and returning `true`. When an unloaded (`LowProcess` / `MiddleLowProcess`) actor runs an item-escort package (`pactor == nullptr`, `pitem != nullptr`) with no `PLDT` location (`pPack->GetPackageLocation() == nullptr`), line `:2538` unconditionally evaluates `pPack->GetPackageLocation()->GetLocReference()`—even though line `:2553` in the very same `if (pitem)` block guards `if (pPack->GetPackageLocation())`—crashing with `0xC0000005`.

## Chronological Witness (`T0..Tk`)
- **T0 (`Package.cpp:909-1014`):** Low/MiddleLow NPC carries an escorted item under a `PTYPE_ESCORT` package with `pPackLoc == nullptr`.
- **T1 (`LowProcess.cpp:3647` / `MiddleLowProcess.cpp:443`):** AI update invokes `LowProcess::ProcessEscort(apActor)`.
- **T2 (`LowProcess.cpp:2481-2520`):** `pitem` is non-null and `IsActorAtLocation(apActor, false, -1.0f)` returns `true` via start-location fallback.
- **T3 (`LowProcess.cpp:2538`):** `pPack->GetPackageLocation()->GetLocReference()` dereferences `nullptr` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Load a minimal `.esp` placing an NPC in an unloaded interior cell with an item in inventory and a `PTYPE_ESCORT` package targeting that item (`PTT_OBJECT`) without a `PLDT` subrecord.
2. Launch `Oblivion64.exe --guard-heap 1` in another cell and advance game time (`set timescale to 1000` or wait 1 hour).
3. **Oracle:** Confirm `0xC0000005` AV at `LowProcess::ProcessEscort` (`LowProcess.cpp:2538`); falsified if `ProcessEscort` handles `pPackLoc == nullptr` without faulting.

## Proposed Fix & Ripple Surface
- Guard `LowProcess.cpp:2538` as `TESObjectREFR* pcont = pPack->GetPackageLocation() ? pPack->GetPackageLocation()->GetLocReference() : 0;` (matching `:2553`) and coordinate with `S-121` at `:2566`.
- Audit `MiddleHighProcess::ProcessEscort` and `HighProcess::ProcessEscort` for identical `GetPackageLocation()->GetLocReference()` assumptions.

- **Audit Unit / Packet:** `AU-1C-5-1` / `PKT-w81c5bl-04` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
