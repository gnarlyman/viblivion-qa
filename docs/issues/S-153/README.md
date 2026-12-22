# S-153: CombatController::CheckDiseaseTransfer unbounded sprintf stack buffer overflow on long disease FULL/GMST strings

| Field | Value |
|---|---|
| **ID** | `S-153` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`CombatController::CheckDiseaseTransfer` (`src/Oblivion/AI/CombatController.cpp:4624-4625`) formats `sContractedDisease.uValue.str` and `pDiseaseMagic->pMagicItem->GetFullName()` into `char szBuffer[0x100]` (`256` bytes) using unbounded `sprintf`. Because `TESFullName::LoadFullNameChunk` (`TESFullName.cpp:25-35`) loads arbitrary `UInt16` (`<= 65,535` byte) `FULL` strings (and OBSE `SetName` permits arbitrary runtime names), any mod or localization where `strlen(sContractedDisease) + 1 + strlen(diseaseName) + 1 > 256` overflows `szBuffer` on a normal melee hit (`Actor.cpp:6893`) and trips the x64 `/GS` security cookie (`0xC0000409`).

## Chronological Witness (`T0..Tk`)
- `T0` (`TESFullName.cpp:29-34`): Load `.esp` (or run OBSE `SetName`) giving a disease `SpellItem` or `sContractedDisease` GMST > 255 combined bytes.
- `T1` (`Actor.cpp:6893`): Diseased combatant hits the player in melee, calling `CheckDiseaseTransfer(target)`.
- `T2` (`CombatController.cpp:4624-4625`): `sprintf` writes > 256 bytes into `char szBuffer[0x100]`, smashing the stack frame (`0xC0000409`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Load a minimal `.esp` setting Rockjoint (`0000A06D`) `FULL` name to 280 chars, run `player.setav resistdisease -100`, and take melee hits from a diseased wolf/rat.
- **Confirming Oracle:** Immediate `0xC0000409` stack buffer overrun at `CombatController::CheckDiseaseTransfer`.

## Proposed Fix & Ripple Surface
- Replace `sprintf(szBuffer, ...)` at `CombatController.cpp:4625` with `snprintf(szBuffer, sizeof(szBuffer), ...)` and audit `CombatController::DisplayDebugText` / `DisplayMagicDebugText` `char[200]` buffers.

- **Audit Unit / Packet:** `AU-1C-4-1` / `PKT-w81c4cc-02` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
