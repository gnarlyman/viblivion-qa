# S-152: CombatController::CastCombatMagic synchronous DrinkPotion self-deletion UAF and un-scrubbed pBuffMagic alias UAF

| Field | Value |
|---|---|
| **ID** | `S-152` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`CombatController::CastCombatMagic` (`src/Oblivion/AI/CombatController.cpp:4633-4702`) caches raw `CombatMagicItem* apMagicItem` across `pAttacker->DrinkPotion(ppotion, 0, true)` (`:4643`). Because `abNow` is `true`, `Actor::DrinkPotion` (`Actor.cpp:12828-12829`) synchronously calls `ReleaseCast(0)` -> `Actor::SpellCast` -> `CombatController::SpellCast` (`:5855-5880`) -> `RemoveMagicItem` (`:4158`), which executes `delete apMagicItem` and zeroes the owning slot (`pRestoreMagic` / `pChosenBuffMagic`). Returning to `CastCombatMagic`, line `4694` (`bLastSpellRestore = apMagicItem == pRestoreMagic`) always evaluates `false` for restore potions, and when `bShowVerboseMessages` (`tv`) is active, line `4699` reads `apMagicItem->pMagicItem->GetFullName()` from freed memory. Additionally, `StartBuff` (`:3881`) aliases `pBuffMagic = apItem` to `pChosen*`, while `RemoveMagicItem`, `SpellCast`, and `SetStrategy` never clear `pBuffMagic`, leaving `pBuffMagic` dangling for `HandleBuff` (`:7469`) and `SaveGame` (`:1007` -> `SaveCombatMagicItemID:1024`) if the potion/scroll is consumed before `HandleBuff` completes.

## Chronological Witness (`T0..Tk`)
- `T0` (`TESScriptFunctions.cpp:6203`): Run console `tv` (`bShowVerboseMessages = true`), or enter `StartBuff` (`CombatController.cpp:3881`) setting `pBuffMagic = pChosenBuffMagic`.
- `T1` (`CombatController.cpp:4643`): `CastCombatMagic` calls `pAttacker->DrinkPotion(ppotion, 0, true)`.
- `T2` (`Actor.cpp:12829` -> `MagicCaster.cpp:852` -> `Actor.cpp:3987`): `ReleaseCast(0)` synchronously dispatches `CombatController::SpellCast`.
- `T3` (`CombatController.cpp:5871,5875` -> `:4158`): `RemoveMagicItem` executes `delete apMagicItem` without clearing `pBuffMagic`.
- `T4` (`CombatController.cpp:4699` / `:7469` / `:1024`): `CastCombatMagic` dereferences freed `apMagicItem->pMagicItem` (and `HandleBuff` / `SaveCombatMagicItemID` dereference freed `pBuffMagic`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Launch `Oblivion64.exe --guard-heap 1`, enable `tv` in console, give an NPC a Restore Health potion (`0000930F`), and damage them in combat until they drink it.
- **Confirming Oracle:** Immediate `0xC0000005` AV at `CombatController::CastCombatMagic` (`CombatController.cpp:4699`) reading freed `CombatMagicItem`.

## Proposed Fix & Ripple Surface
- Cache `MagicItem* pmagic = apMagicItem->pMagicItem;` and `bool bwasRestore = (apMagicItem == pRestoreMagic);` before `switch` in `CastCombatMagic`, and scrub `if (apMagicItem == pBuffMagic) pBuffMagic = 0;` (plus active magic slots) inside `CombatController::RemoveMagicItem` and `SetStrategy`.

- **Audit Unit / Packet:** `AU-1C-4-1` / `PKT-w81c4cc-01` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
