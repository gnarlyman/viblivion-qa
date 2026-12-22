# S-104: `TESObjectCELL::Load` (`'DIDE'`/`EDID`) Unbounded `_alloca(GetChunkSize())` Stack Overflow & Unterminated `strlen` OOB Read

| Field | Value |
|---|---|
| **ID** | `S-104` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `TESObjectCELL::Load` (`src/TESShared/TESObjectCELL.cpp:1892-1897`), the `'DIDE'` (`EDID`) subrecord handler allocates `char* pMessage = (char*)_alloca(apFile->GetChunkSize())` on the thread stack *before* clamping the read via `apFile->GetChunkData(pMessage, 0x200)` and passing `pMessage` to `SetFormEditorID` (`strlen(apEditorID)` at `TESObjectCELL.cpp:999`). Because `TESFile::GetTESChunk` (`TESFile.cpp:976-982`) honors `'XXXX'` extended-length subrecords to set 32-bit `m_actualChunkSize` up to `4 GiB`, an `'XXXX'` (`>= 1 MiB`) + `'EDID'` pair deterministically triggers `0xC00000FD` (`STATUS_STACK_OVERFLOW`) in `_alloca`. Additionally, `TESFile::GetChunkData` (`TESFile.cpp:866, 874-892`) writes nothing when `m_actualChunkSize == 0` and omits NUL termination when `1 <= m_actualChunkSize <= 0x200`, causing `strlen(pMessage)` to read uninitialized/OOB stack memory.

## Chronological Witness (`T0..Tk`)
- **T0 (Plugin fixture):** Enabled `.esp` contains a `CELL` record with `['XXXX'][uint16 4][uint32 0x00400000]['EDID'][uint16 0]`.
- **T1 (`src/TESShared/TESFile.cpp:976-982`):** `TESFile::GetTESChunk` parses `'XXXX'`, advances to `'DIDE'`, and sets `m_actualChunkSize = 0x00400000`.
- **T2 (`src/TESShared/TESObjectCELL.cpp:1894`):** `_alloca(0x00400000)` exceeds the 1 MiB thread stack in `__chkstk` -> `0xC00000FD` (`STATUS_STACK_OVERFLOW`).
- **T2-Alt (`TESFile.cpp:866, 892` -> `TESObjectCELL.cpp:999`):** A `0`-byte or non-NUL `1..0x200`-byte `'EDID'` leaves `pMessage` uninitialized/unterminated for `strlen(pMessage)`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags & Fixture:** `--guard-heap 1` + minimal `.esp` containing one `CELL` record with `'XXXX'` (`0x00400000`) + `'EDID'`.
- **Repro Steps:** Enable the minimal `.esp` in sandbox `Plugins.txt` and launch `Oblivion64.exe --guard-heap 1`.
- **Confirming vs Falsifying Oracle:** Confirmed by deterministic `0xC00000FD` stack overflow in `TESObjectCELL::Load` during startup plugin loading; falsified if `Oblivion64.exe` reaches the Main Menu cleanly.

## Proposed Fix & Ripple Surface
- Replace `_alloca(apFile->GetChunkSize())` with a fixed zero-initialized stack buffer `char pMessage[0x200] = {};` (reading at most `sizeof(pMessage) - 1` bytes so `pMessage[0x1FF]` is always `'\0'`).
- Apply the same fix across all sibling `_alloca(apFile->GetChunkSize())` subrecord loaders (`BirthSigns.cpp:55`, `Package.cpp:507`, `TESAmmo.cpp:65`, `TESClass.cpp:118`, `TESClimate.cpp:47`, `TESCombatStyle.cpp:552`, `TESCreature.cpp:132,140,154`, `TESDataHandler.cpp:1472,1482`, `TESDescription.cpp:145`, `TESEffectShader.cpp:440`, `TESEyes.cpp:68`, `TESFaction.cpp:181,218,226,234`, `TESFile.cpp:1213,1227`).

- **Audit Unit / Packet:** `AU-1B-3` / `PKT-au1b3-06` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
