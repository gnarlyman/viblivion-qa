# S-65: `TESSaveLoadGame::SaveGlobals` / `LoadGlobals` `UInt16` Byte-Size Multiplication Wrap at `>= 8,192` Globals

| Field | Value |
|---|---|
| **ID** | `S-65` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `COVERED_BY_OPEN_PR(#71)` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESSaveLoadGame::SaveGlobals` (`src/TESShared/TESSaveLoadGame.cpp:5065-5096`) serializes a `UInt16` global count (`0..65535`) followed by `8` bytes per `TESGlobal`, up to `524,282` bytes total. However, line `5077` truncates `icount * 8 + 2` into `UInt16 usSize`, wrapping modulo `65,536` whenever `icount >= 8192` (at `8192`, `usSize == 2`), causing `CreateBuffer(usSize)` to overflow by `64..448 KB` and truncating the `.ess` section written by `SaveBuffer`. Symmetrically, `TESSaveLoadGame::LoadGlobals` (`8461-8484`) computes `UInt16 isize = icount * 8;` (wrapping to `0` at `icount == 8192`), allocates a undersized slab (`16` bytes under `GuardHeap::Alloc` for `size == 0`), reads `isize` bytes, and overreads the heap buffer by `64..448 KB` while desynchronizing the `BSFile` stream. Tracked while open PR `#71` remains unmerged on `origin/main`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESSaveLoadGame.cpp:5055-5075`):** Load order defines `>= 8,192` `TESGlobal` records (`icount == 8192`).
- **T1 (`src/TESShared/TESSaveLoadGame.cpp:5077-5079`):** `SaveGlobals` computes `UInt16 usSize = 8192 * 8 + 2` -> `2` and calls `CreateBuffer(2)`.
- **T2 (`src/TESShared/TESSaveLoadGame.cpp:5084-5096`):** Loop writes `65,538` bytes into the 2-byte slab (`0xC0000005` under `--guard-heap 1`, or writes 2 truncated bytes to `.ess`).
- **T3 (`src/TESShared/TESSaveLoadGame.cpp:8463-8475`):** `LoadGlobals` computes `UInt16 isize = 8192 * 8` -> `0`, reads `0` bytes, and reads `65,536` bytes past `ptempBuffer` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `Oblivion64.exe --guard-heap 1` + minimal `.esp` containing `8,000` dummy `GLOB` records.
- **Steps:** Launch with the `.esp` active, enter `coc TestingHall`, and execute `save globals_overflow` (and test `LoadGlobals` against an `8,192`-global `.ess` fixture).
- **Oracle:** Immediate `0xC0000005` heap write AV in `SaveGlobals` at byte 16 and `0xC0000005` heap read AV in `LoadGlobals` at byte 16.

## Proposed Fix & Ripple Surface
- Widen `usSize` / `isize` to `UInt32` (`(UInt32)icount * 8 + 2` and `(UInt32)icount * 8`), cap `icount` collection cleanly at `0xFFFF` so `UInt16 icount` cannot wrap and desynchronize from the write loop, and guard `isize == 0` in `LoadGlobals` (matching open PR `#71`). Audit `SAVE_GLOBAL_SECTION` (`7202-7214`).

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1b-02` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
