# S-Issue: Null `ExtraDataList*` Dereference in `Actor::DropObject` (`Actor.cpp:4339`)

- **Classification:** Game Issue — AI/Inventory (`PB-012` `RAW_PTR_LIFETIME`; check `reoblivion2` for vanilla `if (list)` vs spawned `TESObjectREFR` `m_ExtraList` target)
- **Severity:** HIGH (`0xC0000005` crash)

## Root Cause
In `Actor::DropObject` (`src/Oblivion/AI/Actor.cpp:4332-4340`), the outer branch enters when `!list` is true (`list == nullptr`) and line `:4334` guards `if (list && IsDead(false))`, yet line `:4339` unconditionally executes `list->SetOwnership(pPlayer->GetObjectReference())` whenever the parent cell has an owner and item value `<= fValueofItemForNoOwnership` (or `IsDead(false)`). AI Drop callers (`HighProcess.cpp:6497-6557`, `MiddleHighProcess.cpp:6127,6168`, `LowProcess.cpp:2566`) pass `plist = 0` for unmodified base inventory items (`pExtraObjectList == nullptr`).

## Standalone Reproduction (`Oblivion64.exe`)
1. Load a minimal `.esp` with an NPC inside an owned interior cell carrying an unmodified 1-gold base item and an active AI `Drop` package (also test zero-mod player drop of a freshly added 1-gold item inside any owned IC Market District shop).
2. Enter the cell in `Oblivion64.exe`; when `DropObject` executes with `list == nullptr`, `Oblivion64.exe` crashes with `0xC0000005` at `Actor.cpp:4339`.

- **Audit Unit / Packet:** `AU-1C-2-1` / `PKT-w71c2a-01` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
