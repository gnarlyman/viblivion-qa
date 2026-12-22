### Summary
`PlayerCharacter::CleanOrphanedMagicModifiers` (`PlayerCharacter.cpp:1910-1938`) checks signed `SInt32 actorValue` only for `actorValue < 0x48` (missing `actorValue >= 0`) at `:1931` and `:1937` before executing `RebuiltList[actorValue] += peffect->GetMagnitude()` on local stack array `float RebuiltList[0x48]`. Negative `EFIT.iActorValue` (`EffectItem.cpp:534`) or `ShieldEffect::eAdditionalActorValue` (`ShieldEffect.cpp:140`, including `VALUE_NONE == -1`) survive `Start()` and write out-of-bounds below `RebuiltList` on save-load (`Actor.cpp:5866`) or fast-travel (`PlayerCharacter.cpp:8074`).

### Classification
- **Domain:** Game Issue — Vanilla byte-matching decompilation discrepancy (Signed Bounds Check / Stack Buffer OOB Write)
- **Rule / Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`)
- **Severity:** `HIGH`

### Standalone Reproduction (`Oblivion64.exe` — any save or new game with minimal `.esp`)
1. Enable a minimal `.esp` with a 30s Self Fortify Attribute spell whose `EFIT.iActorValue` is `-4096` (or `-65536`).
2. Launch `Oblivion64.exe`, load any save, run `player.addspell <FormID>`, and cast the spell.
3. Fast-travel on the world map (or run `save test_av` then `load test_av` in console `~`) to trigger `CleanOrphanedMagicModifiers` -> `0xC0000005` stack write access violation.

### Fix Direction
Guard both array writes in `PlayerCharacter::CleanOrphanedMagicModifiers` (`:1930` and `:1936`) with `if (actorValue >= 0 && actorValue < 0x48)` (or `(UInt32)actorValue < 0x48`).

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3a-07` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
