# S-98: `TESObjectREFR` Fixed 260-Byte Stack Overflows (`Activate`, `ReplaceModel`, `InitAnimation`, `GetFormDetailedString`) & Unchecked `strrchr` Write-to-`0x1`

| Field | Value |
|---|---|
| **ID** | `S-98` |
| **Domain** | Game Issue (`viblivion`) / `64-bit / x64` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`, `RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESFullName::Load` (`src/TESShared/TESFullName.cpp:31-35`) and `TESModel::Load` (`src/TESShared/TESModel.cpp:388-392`) read `.esp` `FULL` and `MODL` chunks with `maxSize = 0` (uncapped up to 65,535 bytes) and zero path-separator normalization. Four downstream methods in `src/TESShared/TESObjectREFR.cpp` copy or format those strings into fixed 260-byte (`MAX_PATH` / `0x104`) stack buffers without bounds checks:
1. **`TESObjectREFR::ReplaceModel` (`7582-7586`):** Executes unbounded `strcpy(pfullPathFilename, pcreature->GetModel())` into `char[260]`, calls `char* pslash = strrchr(pfullPathFilename, '\\')` with **no null check**, and immediately runs `strcpy(pslash + 1, pcreatureFileList->m_item)`. Any creature `MODL` using forward slashes (`'/'`) or lacking a directory separator yields `pslash == nullptr` and writes directly to `0x0000000000000001` (`0xC0000005`); long paths overflow `char[260]` (`0xC0000409`).
2. **`TESObjectREFR::Activate` (`7795-7801`):** Formats `"'%s' activated %s '%s'"` with two uncapped `TESFullName` strings via `sprintf` into `char tempString[MAX_PATH]` whenever `Interface::GetTargetREFR() == this` (`0xC0000409`).
3. **`TESObjectREFR::InitAnimation` (`6542-6565`, `6592-6613`):** Unbounded `strcat`/`strcpy` of `TESModel` paths into `char path[260]` across both `CREA_ID` and `NPC__ID` branches.
4. **`TESObjectREFR::GetFormDetailedString` (`4541-4572`):** Unbounded `sprintf` of retained `TESObjectCELL` and `TESWorldSpace` `EDID` strings into `char pcellstring[0x104]` and `char pworldstring[0x104]`.

## Chronological Witness (`T0..Tk`)
- **T0 (`TESFullName.cpp:31-35`, `TESModel.cpp:388-392`):** Plugin load (or OBSE `SetName`/`SetModelPath`) populates a `TESModel` without `'\\'` (or `>= 260` chars) or `TESFullName` (`>= 260` combined chars).
- **T1a (`TESObjectREFR.cpp:7582-7586`):** Spawning the creature triggers `Load3D` -> `ReplaceModel` -> `strrchr(..., '\\') == nullptr` -> `strcpy((char*)0x1, ...)` -> `0xC0000005`.
- **T1b (`TESObjectREFR.cpp:7795-7801`):** Activating a console-selected reference triggers `sprintf(tempString, ...)` past 260 bytes -> `/GS` stack cookie fault `0xC0000409`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `s_refr_buf_bounds.esp` (`CREA` with `MODL = "Creatures/Rat/Skeleton.nif"` + `NIFZ`, and `CONT` ref with 300-char `FULL`).
- **Steps:**
  1. Launch `Oblivion64.exe` and run `player.placeatme <CreaSlashlessID> 1` -> verify deterministic `0xC0000005` write AV at `0x1` in `TESObjectREFR::ReplaceModel`.
  2. Relaunch `Oblivion64.exe`, run `prid <LongNameRefID>` then `activate player` -> verify deterministic `0xC0000409` stack overrun in `TESObjectREFR::Activate`.

## Proposed Fix & Ripple Surface
- Replace unbounded `sprintf`/`strcpy`/`strcat` in `TESObjectREFR::Activate`, `ReplaceModel`, `InitAnimation` (`CREA` + `NPC_`), and `GetFormDetailedString` with `_snprintf_s(..., _TRUNCATE)` / bounded path assembly.
- In `ReplaceModel` (and sibling slash lookups), check both `strrchr(path, '\\')` and `strrchr(path, '/')`, falling back to `pfullPathFilename` when neither separator is present.

- **Audit Unit / Packet:** `AU-1B-2` / `PKT-au1b2-06` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
