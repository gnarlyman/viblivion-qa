### Classification
- **Domain:** Game Issue — Vanilla engine bug (`AI/Combat/Debug/Audio`, Stack `BUFFER_ARITHMETIC`, `PB-004`)
- **PR Relation:** `NONE` (distinct from `G-174`/`S-51`, `S-93`, `S-98`, `S-103`)

### Root Cause
Three fixed-size stack buffers in `src/Oblivion/AI/Actor.cpp` use unbounded formatting/copy calls on runtime-mutable strings:
1. `PrintActorInfo` (`Actor.cpp:14166, 14180`): `sprintf(acBuffer, "ACTOR INFO: %s", apActor->GetFullName())` into `char acBuffer[200]` overflows when `strlen(GetFullName()) >= 188` (`SetActorFullName` accepts up to `0x200` bytes at `TESScriptFunctions.cpp:7314-7325`).
2. `Actor::Kill` (`Actor.cpp:14338-14339`): `sprintf(acBuffer, "%s %s", GetFullName(), sEssentialCharacterDown.uValue.str)` into `char acBuffer[200]` overflows when `strlen(GetFullName()) >= 184` during normal essential-NPC knockdown.
3. `Actor::SpeakSoundFunction` (`Actor.cpp:14690-14691`): `strcpy(wavFileName, apSoundFile)` into `char wavFileName[512]` overflows when `apSoundFile >= 512` bytes (via `SpeakSound` `SCDA` `char input[0x400]` or modded `TESSound` `FNAM`).

### Standalone Reproduction (`Oblivion64.exe`)
- **Repro A (any save/new game, no mods):** In console, run `player.SetActorFullName "<220 A's>"`, `prid 14`, `sdt 9`, `tdt` -> `0xC0000409`.
- **Repro B (any save with an essential NPC, no mods):** Select an essential NPC (`prid 00033907`), run `SetActorFullName "<220 A's>"`, `kill` -> `0xC0000409`.

### Recommended Fix
Replace `sprintf` and `strcpy` at all three sites with `snprintf(..., sizeof(buf), ...)`.

- **Audit Unit / Packet:** `AU-1C-2-1` / `PKT-w71c2b-03` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Status:** **PROMOTED -> [`G-188`](../G-188/README.md)** (confirmed `0xC0000409` in `vib_run_3`, Build `#1`, zero-mod `SetActorFullName` + `sdt 9` + `tdt`, `gs_report.c:220`)
