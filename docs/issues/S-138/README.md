### `PlayerCharacter::GetSaveSize` `UInt16` Wraparound (~64 KB Heap Overflow on `save`) (`PB-004`)
- **Classification:** Game Issue — 16-bit Integer Overflow / Save Buffer Heap Overflow (Vanilla C++ Engine Bug; distinct virtual override companion to `S-1`, `S-59`, `S-85`)
- **Severity:** `CRITICAL` | **PR Relation:** `NONE`
- **Root Cause:** `PlayerCharacter::GetSaveSize` (`PlayerCharacter.cpp:2052-2149`) accumulates `Character::GetSaveSize`, combat/door/conflict lists, `ActiveEffectList`, `pAttributeSkillCounts`, `listTopics * 4`, `KnownEffects`, `listQuestLog * 6`, `FaceGen`, and `(UInt8)(strlen(pfullname) + 1) + 1` in a `UInt16 isize` and returns `UInt16` into `CreateBuffer(isize)` (`TESSaveLoadGame.cpp:1018-1033`, non-reallocating per `FP-008`). When total player record size exceeds `65,535` bytes in late-game/modded saves (or `strlen(pfullname) >= 255` wraps the `UInt8` cast), `isize` wraps modulo `65,536` and `PlayerCharacter::SaveGame` overflows the heap buffer by up to ~64 KB.
- **Standalone Repro:** In `Oblivion64.exe --guard-heap 1`, push player record state > 65,535 B via console (`caqs` + distinct inventory items/active effects via `bat`), then run `save test_pc_savesize_overflow` -> `0xC0000005` heap write AV.

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3a-04` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Cross-Reference:** Distinct `PlayerCharacter::GetSaveSize` virtual override companion to [`S-1`](../S-1/README.md), [`S-59`](../S-59/README.md), and [`S-85`](../S-85/README.md).
