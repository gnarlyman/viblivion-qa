### `PlayerCharacter::LoadGame` Unchecked `ccount` 936-Byte Heap Buffer Overflow (`PB-004`)
- **Classification:** Game Issue — Save Deserialization Heap Buffer Overflow (Vanilla C++ Engine Bounds Bug)
- **Severity:** `CRITICAL` | **PR Relation:** `NONE`
- **Root Cause:** `PlayerCharacter::Revert()` (`PlayerCharacter.cpp:1822`) and the ctor (`:4431`) pre-allocate `pchargenskilluses = new float[0x15]` (84 bytes). In `PlayerCharacter::LoadGame` (`PlayerCharacter.cpp:3081-3090`), an untrusted `UInt8 ccount` (`0..255`) is read from the `.ess` stream, and because `pchargenskilluses` is already non-null, `if (!pchargenskilluses)` is bypassed before calling `LoadGameData(pchargenskilluses, ccount * 4)` (`TESSaveLoadGame.cpp:452-460`, `memcpy`), overflowing the 84-byte heap allocation by up to **936 bytes** when `ccount > 0x15`.
- **Standalone Repro:** Save during prison CharGen (`save test_chargen_overflow`), patch `ccount` in the `0x14` `PlayerCharacter` record of `Saves/test_chargen_overflow.ess` from `0x15` to `0xFF` (with matching payload bytes), and run `load test_chargen_overflow` in `Oblivion64.exe --guard-heap 1` -> `0xC0000005` heap write AV.

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3a-03` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Status:** **PROMOTED -> [`G-185`](../G-185/README.md)** (confirmed `0xC0000005` write AV in `vib_run_14`, Build `#1`, `guard_heap=1`, patched `weye.ess` `ccount=0xFF`, `rva+0x8e5e6c [memcpy.asm:345]`)
