# S-100: `TESObjectCELL::LoadDistant3DFromExternalFile` 16-Bit `NiTArray<float>::SetSize` Truncation Heap Overflow

| Field | Value |
|---|---|
| **ID** | `S-100` |
| **Domain** | Game Issue (`viblivion`) / `Rendering / Vulkan / Shader` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`DISTANT_3D_DATA` (`src/TESShared/DistantLODLoader.h:30-33`) pairs a 32-bit `UInt32 iCount` with `NiTArray<float>` fields (`Locations`, `Rotations`, `Colors`), whose `NiTArray<T>::SetSize(unsigned int uiMaxSize)` (`src/Gamebryo2.0/CORELIBS/NiMain/NiTArrayImpl.h:56-59`) truncates `uiMaxSize` to 16-bit `unsigned short m_usMaxSize` before calling `new float[m_usMaxSize]`. `TESObjectCELL::LoadDistant3DFromExternalFile` (`src/TESShared/TESObjectCELL.cpp:6470-6504`) reads an unchecked `UInt32 icount` from `.lod`, calls `Locations.SetSize(icount * 3)` / `Rotations.SetSize(icount * 3)`, and then reads `uiSize0 = icount * 3 * 4` bytes directly into `m_pBase` via `apFile->BinaryRead`. For any `.lod` entry with `icount >= 21,846` (`21846 * 3 = 65538 -> m_usMaxSize = 2`), `BinaryRead` writes `>= 262,152` bytes into an `8`-byte heap allocation (and `icount * 3 * 4` / `icount * 28` also wrap `UInt32` at higher counts). Open PR `#71` replaces the reader body with `PluginAssetID::ReadDistantCell` while retaining 16-bit `NiTArray<float>` in `DISTANT_3D_DATA` and leaving `LoadDistant3DFromTESFile` untouched.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESWorldSpace.cpp:2513-2514`):** `TESWorldSpace::LoadDistant3DForCell` calls `TESObjectCELL::LoadDistant3DFromExternalFile` for an exterior cell `.lod` file.
- **T1 (`src/TESShared/TESObjectCELL.cpp:6465-6471`):** Reads valid `TESBoundObject` `iformID` and `UInt32 icount = 21846`.
- **T2 (`src/TESShared/TESObjectCELL.cpp:6484` -> `src/Gamebryo2.0/CORELIBS/NiMain/NiTArrayImpl.h:56-59`):** `Locations.SetSize(65538)` truncates `m_usMaxSize` to `2` and allocates `new float[2]` (`8` bytes).
- **T3 (`src/TESShared/TESObjectCELL.cpp:6488-6491`):** `apFile->BinaryRead(pdistantdata->Locations.m_pBase, 262152, &uiComponent, 1)` overflows the 8-byte heap buffer by `262,144` bytes.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Place a temporary 611,700-byte `Data\DistantLOD\Tamriel_0_0.lod` fixture (`itotalcount = 1`, valid vanilla `STAT`/`TREE` `iformID`, `icount = 21846`, followed by `611,688` zero bytes).
2. Run `Oblivion64.exe` under `--guard-heap 1` and execute `cow Tamriel 0 0`.
3. **Confirming Oracle:** Deterministic `0xC0000005` write AV inside `BinaryRead` from `TESObjectCELL::LoadDistant3DFromExternalFile` (`TESObjectCELL.cpp:6491`).
4. **Falsifying Oracle:** Cell loads without faulting under `--guard-heap 1`.

## Proposed Fix & Ripple Surface
- Validate `icount <= 0xFFFF / 3` (or widen `DISTANT_3D_DATA` storage to 32-bit-indexed vectors/arrays and guard 64-bit byte-size arithmetic in both `LoadDistant3DFromExternalFile` / `PluginAssetID::ReadDistantCell` and `Seek`).
- Audit horizontal sibling `TESObjectCELL::LoadDistant3DFromTESFile` (`TESObjectCELL.cpp:6546-6620`) and `NiTArray<T>::SetSize` (`NiTArrayImpl.h:37-69`).

- **Audit Unit / Packet:** `AU-1B-3` / `PKT-au1b3-02` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
