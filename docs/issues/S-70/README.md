# S-70: Null Pointer Dereferences in `TESSaveLoadGame::CreateReference` (`MagicSprayProjectile`), `SaveInitialData`, and `UnloadForm`

| Field | Value |
|---|---|
| **ID** | `S-70` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
Three unchecked null-pointer dereferences exist in `TESSaveLoadGame` reference save/load/unload paths (`src/TESShared/TESSaveLoadGame.cpp`):
1. **`CreateReference:6043-6060` (`MagicSprayProjectile` Guaranteed Load Crash):** `MagicProjectile::Launch` (`MagicProjectile.cpp:362-369`) spawns `MagicSprayProjectile` for `MagicSystem::SPRAY` (`2`), and `SaveInitialData:6613` writes `eType = CREATED_REFERENCE_MAGICPROJECTILE`, `iBoundID = AddNumericIDToArray(2)`. `CreateReference` handles only `case 0`, `case 3`, and `case 1`, leaving `pform == nullptr` for `case 2` (or any corrupted ID) and crashing unconditionally on `pform->SetFormID(aiFormID, true)` (`6059`).
2. **`SaveInitialData:6604` & `6613`:** Line `6577` explicitly warns when a persistent reference has `!GetParentCell() && !GetExtra()->GetPersistentCell()`, then continues to line `6604` and unconditionally dereferences `pref->GetExtra()->GetPersistentCell()->GetWorldSpace()->GetFormID()` (crashing if `GetPersistentCell()` is null or an interior cell with null `GetWorldSpace()`). Line `6613` also dereferences `GetDominantEffect()->GetEffectSetting()` unchecked.
3. **`UnloadForm:5889`:** When `TESObjectREFR::MoveRefToNewSpace` (`TESObjectREFR.cpp:599-600`) calls `UnloadForm(apRef)` with `pParentCell == nullptr`, the `else` branch unconditionally calls `pref->GetWorldSpace()->GetFormID()` without guarding null `GetWorldSpace()`.

## Chronological Witness (`T0..Tk`)
- `T0` (`MagicProjectile.cpp:363`): Casting a `SPRAY` (`2`) effect spawns `MagicSprayProjectile` in `PROCESS_TYPE_HIGH`.
- `T1` (`TESSaveLoadGame.cpp:6613`): `save` writes `CREATED_REFERENCE_MAGICPROJECTILE` with `iBoundID -> 2`.
- `T2` (`TESSaveLoadGame.cpp:6046-6059`): `load` misses all `switch` cases in `CreateReference` and dereferences `pform == nullptr` (`0xC0000005`).
- `T3` (`TESSaveLoadGame.cpp:6577, 6604`): Saving a detached created persistent reference logs line `6577`'s warning and immediately faults dereferencing null `GetPersistentCell()` / `GetWorldSpace()`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Load a minimal `.esp` with a slow Target `SPRAY` (`ProjectileType = 2`) spell (or set projectile type `2` via integrated native OBSE `SetMagicEffectProjectileType`), cast it into open air, run `save pkt08_spray`, and run `load pkt08_spray` -> immediate `0xC0000005` in `TESSaveLoadGame::CreateReference` (`6059`).
2. Detach a created persistent reference by disabling its cell's `.esp`, load the save, and run `save pkt08_detached` -> immediate `0xC0000005` in `TESSaveLoadGame::SaveInitialData` (`6604`).

## Proposed Fix & Ripple Surface
Add `case 2: pNew = new MagicSprayProjectile(); break;` and guard `if (pform) pform->SetFormID(aiFormID, true);` in `CreateReference:6046-6059`; null-guard `pPersistentCell` / `pWorldSpace` (falling back to `pPersistentCell->GetFormID()` for interior persistent cells) and `GetDominantEffect()` in `SaveInitialData:6604,6613`; and null-guard `pref->GetWorldSpace()` / `pcell->GetWorldSpace()` in `UnloadForm:5889,5898`.

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1b-08` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
