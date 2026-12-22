# S-203: Unscrubbed Raw `TESForm*` / `TESObjectREFR*` Caches in OBSE `Hooks_Gameplay.cpp` and `GameMenus.cpp` UAF After `LoadGame` / `pcb`

| Field | Value |
|---|---|
| **ID** | `S-203` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `OBSE_RUNTIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
Nine OBSE gameplay/menu history caches store raw `TESForm*` and `TESObjectREFR*` pointers with zero lifecycle scrub or `FormID` indirection:
- `src/OBSE/Hooks_Gameplay.cpp:9-12`: `g_LastEnchantedItem`, `g_LastCreatedSpell`, `g_LastCreatedPotion`, `g_LastUniqueCreatedPotion` (populated by `OBSEHooks::ItemCreated` at `src/OBSE/EventManager.cpp:1171-1189`).
- `src/OBSE/GameMenus.cpp:579-663`: `s_lastTransactionItem`, `s_transactionHistories[2].{buyer,seller,item}`, `s_lastUsedSigilStone`, `s_lastEnchantedSigilStoneItem`, `s_lastCreatedSigilStoneItem`.

Crafted potions, custom spells, enchanted items, and Sigil Stone items are `0xFFxxxxxx` runtime base forms unconditionally destroyed by `TESSaveLoadGame::DeleteCreatedBaseObjects()` (`src/TESShared/TESSaveLoadGame.cpp:3252,3307-3320`) on `LoadGame` / `NewGame`, while dynamic merchant refs can also be freed by `pcb` / ref deletion. Neither `OBSEHooks::LoadGame` nor `OBSEHooks::NewGame` (`src/OBSE/obse.cpp:117-156`) clears any of these pointers. Subsequent calls to `GetLastCreatedPotion`, `GetLastUniqueCreatedPotion`, `GetLastCreatedSpell`, `GetLastEnchantedItem`, `GetLastSigilStone*`, `GetLastTransactionItem`, or `GetTransactionInfo` (`Commands_Game.cpp:787-829`, `Commands_Menu.cpp:1066-1073,1160-1169`, `Commands_Player.cpp:645-668`) dereference freed memory via `->GetFormID()`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/OBSE/EventManager.cpp:1182-1185`):** Crafting a custom potion caches raw `0xFFxxxxxx` `TESForm*` in `g_LastCreatedPotion`.
- **T1 (`src/TESShared/TESSaveLoadGame.cpp:3252,3307-3320`):** Loading a save invokes `DeleteCreatedBaseObjects()`, freeing the potion form while `g_LastCreatedPotion` remains non-null.
- **T2 (`src/OBSE/Commands_Game.cpp:815`):** Executing `GetLastCreatedPotion` calls `g_LastCreatedPotion->GetFormID()` on the unmapped page (`0xC0000005` under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1`, save `S0`, craft one custom potion with Mortar & Pestle + two matching ingredients, run `load S0`, and run `GetLastCreatedPotion` in the console.
2. **Confirming Oracle:** Immediate `0xC0000005` AV at `Cmd_GetLastCreatedPotion_Execute` (`src/OBSE/Commands_Game.cpp:815`).
3. **Falsifying Oracle:** `GetLastCreatedPotion` returns `0` cleanly across `10/10` runs.

## Proposed Fix & Ripple Surface
- Store `UInt32` numeric `FormID`s instead of raw `TESForm*`/`TESObjectREFR*` across all 9 slots, resolve via `LookupFormByID` at query time (adding null guards in `GetTransactionInfo`), and zero all 9 caches in `OBSEHooks::PreLoadGame`, `LoadGame`, `NewGame`, and `ExitToMainMenu`.

- **Audit Unit / Packet:** `AU-1D-2-1` / `PKT-w81d21-04` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
