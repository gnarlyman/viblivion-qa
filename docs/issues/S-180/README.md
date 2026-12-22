# S-180: MiddleHighProcess::GetSaveSize / HighProcess::GetSaveSize UInt16 wraparound overflows TESSaveLoadGame::m_pBuffer by 64 KB and truncates DeadDetectList icount

| Field | Value |
|---|---|
| **ID** | `S-180` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` (Companion to `S-1`, `S-59`, `S-85`, `S-138`) |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`MiddleHighProcess::GetSaveSize` (`src/Oblivion/AI/MiddleHighProcess.cpp:1828-1866`) and `HighProcess::GetSaveSize` (`src/Oblivion/AI/HighProcess.cpp:1577-1595`) return `UInt16` and sum `MiddleLowProcess::GetSaveSize`, `pRunOncePackage->GetSaveSize()`, `Animation::GetAnimationSaveSize`, `ActiveEffect::GetActiveEffectListSaveSize`, `DeadDetectList.ItemsInList() * 4`, and `pDetectedActorList->ItemsInList() * 0xD` into `UInt16 isize` without overflow checks. In addition, `MiddleHighProcess::SaveGame` (`:1948-1960`) writes every `DeadDetectList` node while storing the count in `UInt16 icount`. Whenever an NPC's serialized process exceeds `65,535` bytes, `isize` wraps modulo `65,536`, `TESSaveLoadGame::CreateBuffer(isize)` allocates an undersized slab, and `SaveGame` overflows `m_pBuffer` by `~64 KB`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/MiddleHighProcess.cpp:1849-1857`):** NPC accumulates `> 65,535` bytes of `ActiveEffectList` / `DeadDetectList` / `pDetectedActorList` state.
- **T1 (`src/Oblivion/AI/MiddleHighProcess.cpp:1831-1865`):** `MiddleHighProcess::GetSaveSize` wraps `UInt16 isize` to `R = total % 65536`; `CreateBuffer(R)` allocates `R` bytes.
- **T2 (`src/Oblivion/AI/MiddleHighProcess.cpp:1944-1961`):** `SaveGame` writes `total` bytes into the `R`-byte heap buffer (`0xC0000005` write AV under `--guard-heap 1` and corrupted `.ess` framing).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Launch `Oblivion64.exe --guard-heap 1`, enter `coc TestingHall`, apply ~1,500 `ActiveEffect` entries (`> 66 KB`) onto an NPC via minimal `.esp` / integrated OBSE `CloneForm` + `AddSpell` (with empty inventory/extra-data changes), and run `save s_mhp_overflow`.
- **Oracle:** Deterministic `0xC0000005` heap write AV past `TESSaveLoadGame::m_pBuffer` under `--guard-heap 1`.

## Proposed Fix & Ripple Surface
- Coordinate with `S-59` / `S-138`: widen `BaseProcess` / `LowProcess` / `MiddleLowProcess` / `MiddleHighProcess` / `HighProcess` / `Actor::GetSaveSize` (and `ActiveEffect::GetActiveEffectListSaveSize`) internal accumulators and return types to `UInt32`, and cap `DeadDetectList` serialization in `GetSaveSize` and `SaveGame` to `0xFFFF` entries where `.ess` format imposes a `UInt16` count field.

- **Audit Unit / Packet:** `AU-1C-5-2` / `PKT-w81c5mh-08` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
