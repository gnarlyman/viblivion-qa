# S-Issue: Unchecked Effect Dereference & Stack Buffer Overflows in `PlayerCharacter::SetSelectedSpell` and `Preload1stPersonAnimsFileList`

- **Classification:** Game Issue - UI/Menu & Buffer/Pointer Safety (Vanilla-inherited C++ bug)
- **Severity:** HIGH | **Rule:** `PB-004` (`BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`) | **PR Relation:** `NONE`

## Root Cause
1. `PlayerCharacter::SetSelectedSpell` (`PlayerCharacter.cpp:3386-3393`) chains `GetCostliestEffect((MagicSystem::Range)3, false)->GetEffectSetting()->GetTextureName()` without null checks (`0xC0000005` on 0-effect spells/scrolls or null `EffectSetting`) and formats `sprintf(picon, "%s\\%s", "Icons", ...)` without bounds into `char picon[MAX_PATH]` (`/GS` `0xC0000409` when `ICON` >= 254 chars).
2. `PlayerCharacter::Preload1stPersonAnimsFileList` (`PlayerCharacter.cpp:595-603`) executes unbounded `strcpy` of `sFirstPersonSkeleton.uValue.str` into `char p1stPersonAnimsDirectory[0x104]` followed by unbounded `strcpy(pslash + 1, "IdleAnims")`, overflowing the stack when `sFirstPersonSkeleton` >= 260 chars or its last `'\\'` lies at offset >= 250.

## Standalone Repro (`Oblivion64.exe`)
- **Zero-`.esp` (`Preload1stPersonAnimsFileList`):** Set `[General] sFirstPersonSkeleton` in `Oblivion.ini` to a 280-char path containing `\` and launch `Oblivion64.exe` -> immediate `0xC0000409`.
- **Minimal `.esp` (`SetSelectedSpell`):** Load a `.esp` containing a 0-`EFIT` `SPEL` in `Oblivion64.exe`; from any save or new game run console `player.addspell <id>` then `player.selectplayerspell <id>` -> immediate `0xC0000005`.

## Proposed Fix
Null-guard `EffectItem*`, `EffectSetting*`, and `GetTextureName()` in `SetSelectedSpell`, replace `sprintf` with `snprintf(picon, sizeof(picon), ...)`, and replace both `strcpy` calls in `Preload1stPersonAnimsFileList` with bounded length-checked writes.

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3a-08` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
