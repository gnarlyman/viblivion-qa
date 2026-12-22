# S-62: `TESSaveLoadGame::GetNumericIDFromArray` & `PurgeSavedDataForLocation` Off-by-One `>` 4-Byte Heap Over-Read

| Field | Value |
|---|---|
| **ID** | `S-62` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `COVERED_BY_OPEN_PR(#144)` |
| **Status** | **OPEN — Stage-3 static proof confirmed; covered by open PR `#144`, queued for Stage-4 verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESSaveLoadGame::GetNumericIDFromArray` (`src/TESShared/TESSaveLoadGame.cpp:3736-3743`) and `TESSaveLoadGame::PurgeSavedDataForLocation` (`:8652-8653`) test `index > m_pNumericIDArray->m_uiSize` instead of `>=` (the same v1.0/v1.1 bug Bethesda fixed in `GetWorldSpaceIDFromArray` at `:3583`). Because `m_pNumericIDArray` is constructed as `NiTLargeArray<UInt32>(100, 50)` (`:8402`) and `SetAtGrow` (`NiTLargeArray.inl:75-82`) only grows when `uiIndex >= m_uiMaxSize`, any save whose numeric ID table count is `100 + 50*k` (`>=` session high-water `m_uiMaxSize`) leaves `m_uiSize == m_uiMaxSize` with zero slack bytes, causing `m_pBase[m_uiSize]` to read 4 bytes past the heap buffer (`0xC0000005` under `--guard-heap 1`).

## Chronological Witness (`T0..Tk`)
- **T0 (`TESSaveLoadGame.cpp:8402`):** `m_pNumericIDArray` allocates `100` `UInt32` slots (`400` bytes, `m_uiMaxSize = 100`).
- **T1 (`TESSaveLoadGame.cpp:6336-6353`):** `LoadNumericIDArrays` reads `isize = 100` non-zero FormIDs, setting `m_uiSize = 100 == m_uiMaxSize`.
- **T2 (`TESSaveLoadGame.cpp:1560`):** `LoadGame` reads a record with `iBoundID = 100` and calls `GetNumericIDFromArray(100)`.
- **T3 (`TESSaveLoadGame.cpp:3740-3742`):** `100 > 100` is false; `m_pBase[100]` reads 4 bytes past the heap allocation.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Place a boundary `.ess` fixture (`m_pNumericIDArray` `isize = 100`, `CreatedReferenceData::iBoundID = 100`) in `Saves\`.
2. Launch `Oblivion64.exe --guard-heap 1` and run `load <fixture_name>` from console.
- **Confirming Oracle:** Immediate `0xC0000005` page-heap AV at `TESSaveLoadGame::GetNumericIDFromArray` (`:3742`).
- **Falsifying Oracle:** Load succeeds under `--guard-heap 1` and returns `0` for index `100`.

## Proposed Fix & Ripple Surface
- Change `>` to `>=` in `GetNumericIDFromArray` (`:3740`) and route `PurgeSavedDataForLocation` (`:8653`) through `GetNumericIDFromArray`, plus snapshot outgoing numeric IDs before `LoadNumericIDArrays` overwrites `m_pNumericIDArray` (all included in open PR `#144`).

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1a-06` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
- **Consolidated Packet:** Absorbed `m_pNumericIDArray` off-by-one `>` findings from `PKT-au1a1b-07` (`GetNumericIDFromArray:3740` & `PurgeSavedDataForLocation:8653`; `COVERED_BY_OPEN_PR(#144)`).
