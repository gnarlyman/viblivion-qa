## Summary
Seven functions in `PlayerCharacter.cpp` format unbounded strings (`sTrackLevelUpPath`, `TESFullName`, icon/NIF paths, and GMSTs) into fixed `256`–`2000` byte stack buffers and a `FormHeap_Allocate(260)` heap buffer via raw `sprintf`:
- `ExportProgressData:10137,10221` (`char acPath[0x104]`, `char acSpell[MAX_PATH]`; `bTrackLevelUps` defaults `true` at `:365` — any `sTrackLevelUpPath` `>= 243` chars overflows `acPath` without any `.esp`)
- `GoToExteriorJailMarker:7843,7845` (`sprintf(pstring, "%s ...", pstring, ...)` — overlapping source/destination C/C++ UB on every jail skill-loss message, plus unbounded loop append into `char pstring[2000]`)
- `CloneInventory3D:9140-9170` (`char[0x104]` stack buffers + `FormHeap_Allocate(260)` heap buffer)
- `CheckPoisonWeapon:6568` (`char[256]`), `PoisonWeapon:6585` (`char[260]`), `AddQuestStageItem:10359,10370` (`char[0x104]`), `AdvanceSkill:8325,8336` (`char[500]`)

## Standalone Repro (`Oblivion64.exe`)
1. Launch `Oblivion64.exe`, open console from any save, and run `setini "sTrackLevelUpPath:GamePlay" "<248 'A' chars>"` (or set `STrackLevelUpPath` to `>= 243` chars under `[GamePlay]` in `Oblivion.ini`).
2. Run `advlevel` and complete `LevelUpMenu`.
3. `ExportProgressData` (`PlayerCharacter.cpp:10137`) overflows `acPath[260]` -> `0xC0000409` `/GS` abort.

## Fix Direction
Replace all 7 `sprintf` sites with `snprintf(buf, sizeof(buf), ...)`, track write offset `len += snprintf(pstring + len, sizeof(pstring) - len, ...)` in `GoToExteriorJailMarker` to eliminate overlapping-buffer UB, and size `CloneInventory3D`'s `FormHeap_Allocate` dynamically to `strlen(...) + 1`.

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3b-03` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
