# S-64: `TESSaveLoadGame::LoadFileName` Uninitialized Stack Buffer on `clength == 0` & Unchecked Temp-Effects Slab Over-Read

| Field | Value |
|---|---|
| **ID** | `S-64` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`BSTempEffectDecal::SaveGame` (`src/TESShared/TempEffects/BSTempEffectDecal.cpp:130-134`) and `BSTempEffectGeometryDecal::SaveGame` (`BSTempEffectGeometryDecal.cpp:179-183`) call `SaveFileName(0)` when `spDecalTexture == nullptr`, serializing `UInt8 clength = 0` (`TESSaveLoadGame.cpp:3785-3788`). On load, both `LoadGame` methods (`:184-186`, `:242-244`) pass an uninitialized `char ptextureFileName[0x104]` buffer to `if (pSaveLoadGame->LoadFileName(ptextureFileName))`. When `clength == 0`, `LoadFileName` (`TESSaveLoadGame.cpp:3899-3916`) skips `memset(apFileName, 0, MAX_PATH)` and returns non-null `apFileName`, passing 260 uninitialized, non-NUL-terminated stack bytes directly to `tes->CreateTextureImage(ptextureFileName, 0, 0)`. Furthermore, `LoadFileName` reads `1 + clength` bytes from `m_pBuffer` without checking the end of `LoadFinalData`'s exact-sized `g_formHeap.AllocateMemory(isize, 1)` buffer (`:5826`), over-reading up to 255 bytes on truncated temp-effects data (`0xC0000005` under `--guard-heap 1`).

## Chronological Witness (`T0..Tk`)
- **T0 (`BSTempEffectDecal.cpp:130-134`, `TESSaveLoadGame.cpp:3785-3788`):** Missing decal texture saves `clength = 0`.
- **T1 (`TESSaveLoadGame.cpp:5826-5832`):** `LoadFinalData` allocates `isize`-byte `m_pBuffer` on `FormHeap` and calls `LoadTempEffectsList()`.
- **T2 (`BSTempEffectDecal.cpp:184-186`):** Uninitialized `char ptextureFileName[0x104]` is passed to `LoadFileName`.
- **T3a (`TESSaveLoadGame.cpp:3903-3915`):** On `clength == 0`, `LoadFileName` skips `memset` and returns non-null `ptextureFileName` -> `CreateTextureImage` reads uninitialized stack garbage.
- **T3b (`TESSaveLoadGame.cpp:3901,3913`):** On truncated `LoadFinalData` (`1 + clength > remaining`), `memcpy` over-reads `m_pBuffer` by up to 255 bytes (`0xC0000005` under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Place minimal `.ess` Temp Effects List fixtures (`Fixture A`: `clength = 0`; `Fixture B`: `clength = 255` exceeding `LoadFinalData` `isize`) in `Saves\`.
2. Launch `Oblivion64.exe --guard-heap 1` and run `load <fixture_B>` and `load <fixture_A>` from console.
- **Confirming Oracle:** `Fixture B` faults with `0xC0000005` at `TESSaveLoadGame::LoadFileName` (`:3913`); `Fixture A` invokes `CreateTextureImage` on uninitialized stack bytes.
- **Falsifying Oracle:** `Fixture B` fails cleanly without OOB read, and `Fixture A` returns `nullptr` from `LoadFileName` on `clength == 0`.

## Proposed Fix & Ripple Surface
- In `LoadFileName` (`:3899-3916`), zero `apFileName[0]` and return `nullptr` when `clength == 0` (matching both callers' `if (LoadFileName(...))` contract), clamp `SaveFileName` lengths `>= MAX_PATH`, and track/enforce `m_pBufferEnd` across `LoadFinalData` -> `LoadTempEffectsList()` (`:5826-5837`).

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1a-08` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
