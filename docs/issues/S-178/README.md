# S-178: Dangling `MiddleHighProcess::pCommandingActor` UAF on Caster Deletion (`CheckDeletedCaster` Ordering & Missing `ReferDestructorNullOut` Scrub)

| Field | Value |
|---|---|
| **ID** | `S-178` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-002` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`MiddleHighProcess::pCommandingActor` (`MiddleHighProcess.h:660`) stores a raw non-refcounted `Actor*` set by `CommandEffect::InitCommandedActor` (`CommandEffect.cpp:77`). Three teardown bugs leave it dangling when a `0xFFxxxxxx` commanding/reanimating caster is destroyed:
1. `CommandEffect::CheckDeletedCaster` (`CommandEffect.cpp:139-145`) and `ReanimateEffect::CheckDeletedCaster` (`ReanimateEffect.cpp:355-361`) call `ActiveEffect::CheckDeletedCaster(apCaster)` **before** `Dispel(true)`, zeroing `this->pCaster = 0` (`ActiveEffect.cpp:680`) so `Finish()` sees `GetCaster() == nullptr` and skips `CleanupCommandedActor` (`SetCommandingActor(0)`).
2. `ReanimateEffect::Finish()` (`ReanimateEffect.cpp:122`) passes `abClearCommandingActor = false` even on normal expiration.
3. `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3492-3625`) never scrubs `pCommandingActor`.

## Chronological Witness (`T0..Tk`)
- **T0 (`CommandEffect.cpp:77`):** Dynamic `0xFFxxxxxx` caster `C` commands or reanimates surviving actor `M` (`M->pCurrentProcess->pCommandingActor = C`).
- **T1 (`ProcessLists.cpp:3573` -> `CommandEffect.cpp:141` -> `ActiveEffect.cpp:680`):** `C` is destroyed (`pcb` / `UnLoadAllTempData`); `ActiveEffect::CheckDeletedCaster` zeroes `this->pCaster = 0` before `Dispel(true)` invokes `Finish()`.
- **T2 (`CommandEffect.cpp:68-70`):** `Finish()` sees `pcaster == nullptr` and skips `CleanupCommandedActor`; `C` is freed while `pCommandingActor` still points to `C`.
- **T3 (`HighProcess.cpp:640` / `MiddleHighProcess.cpp:1905`):** Next AI tick (`IsInCombat(1)`) or `save` (`GetFormID()`) reads freed `C` (`0xC0000005` under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1`, spawn a `0xFFxxxxxx` NPC `C` (`player.PlaceAtMe <BaseNPCFormID> 1`), run `<C_refID>.Cast 0003C413 <M_refID>` on a persistent NPC `M`, disable `C`, move `player` and `M` to another cell, run `pcb`, and tick 1 frame or `save`.
2. Oracle: Deterministic `0xC0000005` AV at `HighProcess.cpp:640` or `MiddleHighProcess.cpp:1905`.

## Proposed Fix & Ripple Surface
- In `CommandEffect::CheckDeletedCaster` and `ReanimateEffect::CheckDeletedCaster`, run `CleanupCommandedActor` / `Dispel(true)` **before** zeroing `this->pCaster` (and clear `pCommandingActor` in `ReanimateEffect`), and add an explicit `pproc->GetCommandingActor() == apActor` scrub across `pPlayer` and process lists `0..4` in `ProcessLists::ReferDestructorNullOut`.

- **Audit Unit / Packet:** `AU-1C-5-2` / `PKT-w81c5mh-06` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
