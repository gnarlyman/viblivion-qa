# S-ISSUE: Off-by-one `aiSpecial > 3` wrap in `PlayerCharacter::LevelUp:6422` accesses OOB `iSpecializationCount[3]` (`pad5BB`) and skews specialization decay

- **Classification:** Game Issue — Engine / `PlayerCharacter` Off-by-One OOB Array Access (`PB-006` / `BUFFER_ARITHMETIC`; check retail asm for vanilla bug vs decompilation `jg`/`jge` discrepancy)
- **Severity:** MEDIUM | **PR Relation:** NONE

## Root Cause
`PlayerCharacter::iSpecializationCount` is `char[3]` (`PlayerCharacter.h:1533`, indices `0..2`), followed by `UInt8 pad5BB` (`:1535`) and `SInt32 iNumberTraining` (`:1536`). `PlayerCharacter::LevelUp` (`PlayerCharacter.cpp:6412-6423`) wraps `aiSpecial` with `if (aiSpecial > 3) aiSpecial = 0;` instead of `>= 3`, visiting indices `0,1,2,3,0,1,2,3,0,1` across 10 iterations. Index `3` (`pad5BB`) is read (and decremented if positive) twice on every level-up (strict C++ OOB UB) while wasting 2 of 10 specialization counter decrements.

## Standalone Repro (`Oblivion64.exe`, zero `.esp`)
1. In-game near a bed (e.g. `coc WawnetInn`), open console (`~`) and run `sdt 10` and `tdt`.
2. Run `showclassmenu` and pick `Thief` (so `Sneak` is a Major Skill), then run `player.advskill sneak 10` (or stay default `Warrior` and run `player.advskill blade 10`).
3. Sleep 1 hour in a bed and complete the Level Up menu.
4. Observe `Stealth` drop `10 -> 8` instead of `10 -> 7` (or `Combat` drop `10 -> 7` instead of `10 -> 6`).

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3b-08` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
