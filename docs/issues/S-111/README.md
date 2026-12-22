# S-111: TES::LoadGame trusts unchecked UInt32 DeadCount icount over UInt16 block isize, causing multi-GB heap out-of-bounds read

| Field | Value |
| :--- | :--- |
| **Status** | OPEN (Static Audit Candidate — awaiting runtime proof) |
| **Rule / Severity** | `PB-004` / `HIGH` |
| **PR Relation** | `NONE` |
| **Primary Location** | `src/TESShared/TES.cpp:2874-2894` (`TES::LoadGame`) |

## Summary
`LOAD_GLOBAL_BLOCK("TES Class", tes->LoadGame())` allocates a `UInt16 isize` buffer via `CreateBuffer(isize)` and reads `isize` bytes from the `.ess` save file. `TES::LoadGame()` then reads an unchecked `UInt32 icount` and executes `icount` iterations of `LoadNumericID(4)` + `LoadGameData(2)` (`6` bytes/iter via raw `memcpy` + `AdvanceBuffer`) without validating `icount` against the remaining block bytes. `LOAD_BLOCK_END` runs only after the loop finishes, allowing truncated, corrupted, or `GetSaveSize()`-wrapped `.ess` files to read up to ~25.7 GB past the heap buffer.

## Witness
1. **T0:** `.ess` `"TES Class"` block specifies `isize = 14` and `icount = 0x00010000`.
2. **T1:** `CreateBuffer(14)` allocates 14 bytes; `TES::LoadGame()` consumes 4 bytes for `icount` (10 bytes remaining).
3. **T2:** Iteration 1 completes within buffer (4 bytes remaining); iteration 2 reads 2 bytes past `pBuffer + 14` (`TES.cpp:2885-2886`), and subsequent iterations march linearly across heap pages until `STATUS_ACCESS_VIOLATION`.

## Runtime Proof Plan
Patch the 4-byte `icount` field in a valid `.ess` `"TES Class"` global section (`isize = 14`) to `0x00010000` and load it in `Oblivion64.exe` under page heap / `--guard-heap 1`; confirm out-of-bounds read fault at `TES.cpp:2885-2886`.

- **Audit Unit / Packet:** `AU-1B-4-1` / `PKT-w71b41-03` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
