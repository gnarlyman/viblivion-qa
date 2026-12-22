# S-63: `TESSaveLoadGame` Unchecked `header.iSize` / `BufferHeader::iSize` Heap Over-Read on Undersized Change Records

| Field | Value |
|---|---|
| **ID** | `S-63` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESSaveLoadGame::LoadGame` (`src/TESShared/TESSaveLoadGame.cpp:1625-1823`) never validates that a changed-form record's `header.iSize` satisfies the minimum fixed initial-data header size required by `header.iFlags` (`0x2C` for moved reference `0x80000000`, `0x24` for created reference `0x2`). For an unloaded moved reference with `1 <= header.iSize < 0x2C` (from a malformed/truncated `.ess` or `UInt16` `GetSaveSize` wraparound), `:1809-1821` allocates `header.iSize + 4` bytes and caches it in `m_pNewChanges`. When the target cell later loads (`:4636`) or another save loads/reverts (`:1688`, `:6501`), `memcpy(&movedData, pbuffer + 4, 0x2C)` unconditionally reads `44` bytes past the undersized heap allocation (up to 43 bytes OOB; `0xC0000005` under `--guard-heap 1`). Not covered by PR `#144`.

## Chronological Witness (`T0..Tk`)
- **T0 (`TESSaveLoadGame.cpp:1627-1634`):** `LoadGame` peeks `0x2C` bytes for a moved ref with `header.iSize = 0x28` (`40`), resolves an unloaded cell, and seeks back `-0x2C`.
- **T1 (`TESSaveLoadGame.cpp:1809-1821`):** `CreateBuffer(0x28 + 4)` allocates `44` bytes (`4`-byte `BufferHeader` + `40`-byte payload) and stores it in `m_pNewChanges`.
- **T2 (`TESSaveLoadGame.cpp:4636` / `:1688`):** Cell load or next `LoadGame` executes `memcpy(&movedData, pbuffer + 4, 0x2C)`, reading `4` bytes past the `44`-byte heap block into the guard page (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Place a `.ess` fixture containing an unloaded moved reference with `header.iSize = 0x28` in `Saves\`.
2. Launch `Oblivion64.exe --guard-heap 1`, run `load <fixture_name>`, then `coc <dest_cell_edid>`.
- **Confirming Oracle:** Immediate `0xC0000005` page-heap AV in `memcpy` at `TESSaveLoadGame.cpp:4636` (or `:1688`).
- **Falsifying Oracle:** Loader rejects the undersized record during `LoadGame` and `coc` completes without AV.

## Proposed Fix & Ripple Surface
- Validate `header.iSize >= RequiredInitialDataSize(header)` (and remaining file bytes) before peeking/allocating in `LoadGame` (`:1554-1821`), and validate `bufferHeader.iSize` before reading initial data in `:855-868`, `:1688`, `:4614`, `:4636`, `:6501`, and `:8606-8640`.

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1a-07` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
- **Consolidated Packet:** Absorbed unchecked `ChangeData` `BufferHeader::iSize` consumer sites from `PKT-au1a1b-07` (`CreateChangedReference:4612,4634`, `RevertCurrentChanges:6501`, `CleanUpExpiredData:7749-7787`, `PurgeSavedDataForLocation:8621-8649`; all unfixed in PR `#144`).
