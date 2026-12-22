# `TESForm::AddCompileIndex` Corrupts Null FormID `0` to `(compileIndex << 24)`

- **Classification:** Game Issue — Vanilla byte-matching decompilation discrepancy (`PB-006` / `MOD_LIMITS`)
- **Severity:** MEDIUM | **PR Relation:** `COVERED_BY_OPEN_PR(#71)`
- **Location:** `src/TESShared/TESForm.cpp:1454-1468` (`TESForm::AddCompileIndex`)

## Root Cause
`TESForm::AddCompileIndex` tests `if ((aiID == 0 || aiID > 0x7FF) && apFile)` instead of `if (aiID > 0x7FF && apFile)`. When `apFile` has no Master #0 at compile index `0` (e.g., any standalone `.esp` with 0 masters loaded at compile index `>= 1`), null FormID `0` is rewritten to `(apFile->GetCompileIndex() << 24)` (`0x01000000`). This corrupts optional null FormID fields across `TESWeather`, `EffectItem`, `EffectSetting`, `TESTopic`, and `TESTopicInfo`, and causes an infinite loop in `TESObjectDOOR::InitItem` (`TESObjectDOOR.cpp:315-341`) when `plastlist->Remove((TESForm*)0x01000000)` fails to unlink a non-terminal `(TESForm*)0` node.

## Standalone Reproduction (`Oblivion64.exe`)
1. Enable a minimal standalone `.esp` (0 masters in `TES4` header) after `Oblivion.esm` in `Plugins.txt` containing a `DOOR` record with `TNAM` entries `0x0000003C`, `0x00000000`, `0x0000003C`.
2. Launch `Oblivion64.exe`.
3. Observe deterministic startup hang inside `TESObjectDOOR::InitItem`.

- **Audit Unit / Packet:** `AU-1B-4-2` / `PKT-w71b42-02` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
