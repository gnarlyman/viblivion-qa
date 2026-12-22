# S-92: `InventoryChanges::SetBestSoulGem` Guaranteed Null-Pointer Dereference on Base-Container Soul Gems & Empty-List Infinite Loop

| Field | Value |
|---|---|
| **ID** | `S-92` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`, `ITERATOR_INVALIDATION`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`InventoryChanges::SetBestSoulGem(Actor* apActor)` (`src/TESShared/InventoryChanges.cpp:1226-1285`) contains two concrete bugs in Pass 1 over the caster's base `TESContainer` (`1244-1284`):
1. **Guaranteed Null Dereference (`1277`):** For any positive-count (`i_count > 0`) empty soul gem `papp` in the base container, if `pitem != nullptr` line `1260` executes `continue;`, so every positive-count base soul gem reaching line `1277` has `pitem == nullptr`. Line `1277` then evaluates `if (pNpc && pitem->GetContainerObject() != pBlackSoulGem)` (dereferencing null `pitem` instead of checking `papp != pBlackSoulGem`), crashing with `0xC0000005` whenever the soul-trapped victim is a `TESNPC`.
2. **Infinite Loop Hang (`1264-1273`):** When `i_count < 0` and `pitem != nullptr`, `while (pextralist)` only advances `pextralist` inside `if (ExtraDataList* pextra = pextralist->m_item)`, spinning forever on an allocated empty `BSSimpleList` head node (`m_item == nullptr`, as created by `ItemChange::ItemChange` at `1629`).

## Chronological Witness (`T0..Tk`)
- **T0 (`SoulTrapEffect.cpp:102-122`):** Caster whose base `TESContainer` has an unmodified empty `TESSoulGem` kills a soul-trapped `TESNPC`; `SoulTrapEffect::Finish` calls `pinventory->SetBestSoulGem(ptargetActor)`.
- **T1 (`InventoryChanges.cpp:1231, 1252-1257`):** `pNpc != nullptr`; Pass 1 finds `papp` with `pitem = GetObjectInList(papp, true, 0) == nullptr` and `inumber = pcontainer->i_count > 0`.
- **T2 (`InventoryChanges.cpp:1277`):** Evaluates `pitem->GetContainerObject()` on `pitem == nullptr` -> deterministic `0xC0000005` crash.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Enable a minimal `.esp` adding 1 empty Petty Soul Gem (`0x00015B8E`) to `Player` (`0x00000007`) base `TESContainer`.
2. Launch `Oblivion64.exe --guard-heap 1`, start a new game, cast Soul Trap on any NPC, and kill that NPC while Soul Trap is active.
- **Confirming Oracle:** Immediate `0xC0000005` access violation at `InventoryChanges::SetBestSoulGem` (`InventoryChanges.cpp:1277`).
- **Falsifying Oracle:** Soul Trap expiry/death on a `TESNPC` completes cleanly without faulting.

## Proposed Fix & Ripple Surface
- Change line `1277` from `pitem->GetContainerObject() != pBlackSoulGem` to `papp != pBlackSoulGem`, add `else break;` (matching Pass 2 line `1300`) inside `while (pextralist)` at lines `1264-1273`, and add a `if (!pinventory) return;` null guard in `SoulTrapEffect::Finish` (`SoulTrapEffect.cpp:121-122`).

- **Audit Unit / Packet:** `AU-1B-1` / `PKT-au1b1-09` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
