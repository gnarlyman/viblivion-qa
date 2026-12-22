# S-112: Stack buffer overruns in TES::PreloadTemporaryParticleEffects (sprintf MAX_PATH) and TES::SaveWorld (strcpy/strcat 0x104 from 0x200 script param)

| Field | Value |
| :--- | :--- |
| **Status** | **PROMOTED -> [`G-187`](../G-187/README.md)** (confirmed `0xC0000409` in `vib_run_2`, Build `#1`, zero-mod `SaveWorld <300 'A's>`, `gs_report.c:220` / `TES.cpp:1764`) |
| **Rule / Severity** | `PB-004` / `HIGH` |
| **PR Relation** | `NONE` |
| **Primary Location** | `src/TESShared/TES.cpp:980-1013` (`TES::PreloadTemporaryParticleEffects`), `src/TESShared/TES.cpp:1749-1766` (`TES::SaveWorld`) |

## Summary
Two unbounded C-string formatting sinks in `TES.cpp` overrun `260`-byte (`MAX_PATH` / `0x104`) stack buffers:
1. `TES::SaveWorld(const char* apFileName)` copies `apFileName` and appends `".hkx"` via raw `strcpy` + `strcat` into `char pfileName[0x104]` (`260` B), whereas its direct script/console caller `Script::SaveWorldFunction` (`TESScriptFunctions.cpp:3701-3709`) parses a `0x200`-byte (`512` B) filename buffer and forwards it unchecked.
2. `TES::PreloadTemporaryParticleEffects()` formats `"Data\\Textures\\%s"` with uncapped `GMST` strings (`sBloodTextureDefault`, `sBloodTextureExtra1`, `sBloodTextureExtra2`) via raw `sprintf` into `char texname[MAX_PATH]` (`260` B).

## Witness
1. **SaveWorld:** Console/script executes `SaveWorld` with a 300-char argument while Havok world `pw` is active -> `SaveWorldFunction` stores 300 chars in `char[0x200]` -> `TES::SaveWorld` writes 305 bytes into `char[0x104]` (`TES.cpp:1759`) -> `/GS` `0xC0000409` stack overrun.
2. **PreloadTemporaryParticleEffects:** `.esp` overrides `sBloodTextureDefault` with a 280-char string (`XGameSetting.cpp:55-61`) -> `TES::PreloadTemporaryParticleEffects()` writes 295 bytes into `char texname[260]` (`TES.cpp:999`) -> `/GS` `0xC0000409` stack overrun.

## Runtime Proof Plan
Launch standalone `Oblivion64.exe` (no `.esp` needed), enter any loaded world/cell, open the console, and execute `SaveWorld` with a 300-character filename; confirm immediate `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`). Also verify `.esp` override of `sBloodTextureDefault` (>245 chars) triggers `0xC0000409` during particle preload.

- **Audit Unit / Packet:** `AU-1B-4-1` / `PKT-w71b41-04` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
