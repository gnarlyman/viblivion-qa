# S-107: Unscrubbed `ExtraAction::pActionRef` Dangles After Activator/Trap-Trigger Teardown (`GetActionRef` / `Activate` UAF)

| Field | Value |
|---|---|
| **ID** | `S-107` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **Status** | **PROMOTED -> [`G-182`](../G-182/README.md)** (confirmed `0xC0000005` UAF in `vib_run_13856`, Build `#355`, `--guard-heap 1`, `rva+0x19e038 [TESScriptFunctions.cpp:3419]`; `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ExtraAction::pActionRef` (`src/TESShared/ExtraDataObjects.h:20`) caches a raw, non-refcounted `TESObjectREFR*` whenever a reference activates a scripted object (`TESObjectREFR::Activate`, `src/TESShared/TESObjectREFR.cpp:7805`) or triggers a Havok trap (`TESTrapListener`, `src/TESShared/Havok/TESTrapListener.cpp:610`). `SetActionRef(0)` is never called after `RunScript()` or overlap exit, and no destructor sink (`~TESObjectREFR`, `~Actor`, `ReferDestructorNullOut`) scrubs `ExtraAction::pActionRef`. When a `0xFFxxxxxx` summoned creature or temporary reference triggers a trap/scripted activator and is subsequently freed (summon expiry or `pcb`), `pActionRef` dangles permanently on the target reference.

## Chronological Witness (`T0..T3`)
- **T0** (`src/TESShared/TESObjectREFR.cpp:7804-7805`, `src/TESShared/Havok/TESTrapListener.cpp:608-611`): Dynamic `0xFFxxxxxx` ref `A` triggers trap or scripted activator `T`, setting `T`'s `ExtraAction::pActionRef = A`.
- **T1** (`src/TESShared/TESObjectREFR.cpp:7812`): `Activate` / `TESTrapListener` returns leaving `pActionRef == A`.
- **T2** (`src/TESShared/TESObjectREFR.cpp:3208-3248`): `A` expires or is purged by `pcb`; `~TESObjectREFR` frees `A` without clearing `T`'s `ExtraAction::pActionRef`.
- **T3** (`src/TESShared/TESScriptFunctions.cpp:3418, 470`): `GetActionRef` or `Activate` on `T` dereferences freed `A` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1`, zero mods (`NONE`).
- **Steps:** `coc Vilverin01`, summon a creature `<A>` onto pressure plate `<T>` (or run `<T>.Activate <A> 1` on a non-self-activating scripted object), verify `<T>.GetActionRef` prints `<A>`, let the summon expire, and run `<T>.GetActionRef`.
- **Oracle:** Confirm `0xC0000005` AV at `Script::GetActionRefFunction` (`TESScriptFunctions.cpp:3418`); falsified if `pActionRef` is cleared before `T3`.

## Proposed Fix & Ripple Surface
- Track `ExtraAction` holders (or store/validate `FormID` via `TESForm::GetFormByNumericID` in `ExtraAction`, or scrub active `ExtraAction::pActionRef` holders during `~TESObjectREFR`), ensuring both `GetActionRefFunction` (`:3418`) and `ActivateFunction` (`:470`) cannot dereference a freed `TESObjectREFR*`.
- Audit sibling `ExtraDataList::SetOriginalReferenceExtra` (`ExtraDataList.cpp:4810-4816`) for missing `else` duplicate-node insertion.

- **Audit Unit / Packet:** `AU-1C-1d` / `PKT-au1c1d-04` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
