# S-106: Unscrubbed `ExtraTravelHorse::pHorse` UAF on Dynamic Horse/Ref Teardown & Null Deref in OBSE `GetTravelHorse`/`SetTravelHorse`

| Field | Value |
|---|---|
| **ID** | `S-106` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-001`, `PB-011` (`RAW_PTR_LIFETIME`, `OBSE_RUNTIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` |
| **Status** | **PROMOTED -> [`G-183`](../G-183/README.md)** (confirmed `0xC0000005` UAF in `vib_run_13857`, Build `#355`, `--guard-heap 1`, `rva+0x473aab [Commands_MiscReference.cpp:91]`; `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ExtraTravelHorse::pHorse` (`src/TESShared/ExtraDataObjects.h:1339`) stores a raw, non-refcounted `TESObjectREFR*`. Built-in x64 OBSE `Cmd_SetTravelHorse_Execute` (`src/OBSE/Commands_MiscReference.cpp:95-119`) writes any `TESObjectREFR*` (including `0xFFxxxxxx` summoned/temp references or `NULL`) directly into `xHorse->pHorse` without calling `ExtraDataList::SetTravelHorse` or validating `IsHorse()`. Neither `ProcessLists::ReferDestructorNullOut` (`src/Oblivion/AI/ProcessLists.cpp:3604-3605`, which only clears `Character::pHorseRider` via `SetHorse(0)`) nor `TESObjectREFR::~TESObjectREFR` ever scrubs `EXTRA_TRAVELHORSE`, leaving `pHorse` dangling once a `0xFFxxxxxx` reference is freed—and `Cmd_GetTravelHorse_Execute` (`:91`) / `Cmd_SetTravelHorse_Execute` (`:108`) unconditionally dereference `xHorse->pHorse->GetFormID()` without a null check.

## Chronological Witness (`T0..T2`)
- **T0** (`src/OBSE/Commands_MiscReference.cpp:105-116`): `<npcRef>.SetTravelHorse <dynRef>` stores raw `0xFFxxxxxx` `TESObjectREFR*` (or `NULL` via a null script `ref` var) in `ExtraTravelHorse::pHorse`.
- **T1** (`src/Oblivion/AI/Actor.cpp:11069`, `src/Oblivion/AI/ProcessLists.cpp:3604-3605`): `<dynRef>` is freed on summon expiry or `pcb` / `UnLoadAllTempData`; `ReferDestructorNullOut` leaves `ExtraTravelHorse::pHorse` pointing to freed memory.
- **T2** (`src/OBSE/Commands_MiscReference.cpp:91, 108`, `src/Oblivion/AI/LowProcess.cpp:2281`, `src/Oblivion/AI/FleePackage.cpp:404`): `GetTravelHorse`, `SetTravelHorse`, or NPC AI horse checks dereference freed/null `pHorse` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1`, zero mods (`NONE`).
- **Steps:** Summon a creature (or `placeatme` a temp item `<dynRef>`), run `<npcRef>.SetTravelHorse <dynRef>` on a persistent NPC, let the summon expire (or `coc` away + `pcb`), and run `<npcRef>.GetTravelHorse`.
- **Oracle:** Confirm `0xC0000005` AV at `Commands_MiscReference.cpp:91` (or `LowProcess.cpp:2281`); falsified if `EXTRA_TRAVELHORSE` is scrubbed prior to free.

## Proposed Fix & Ripple Surface
- Guard `xHorse->pHorse` for non-null before `GetFormID()` in `Cmd_GetTravelHorse_Execute` / `Cmd_SetTravelHorse_Execute`, validate horse/actor target (or mark `SetTargeted(true)`), and delegate mutations to `ExtraDataList::SetTravelHorse` so `NULL` removes `EXTRA_TRAVELHORSE`.
- Scrub `ExtraTravelHorse` (`if (pactor->GetTravelHorse() == apActor) pactor->GetExtra()->SetTravelHorse(0);`) during reference destruction.

- **Audit Unit / Packet:** `AU-1C-1d` / `PKT-au1c1d-03` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
