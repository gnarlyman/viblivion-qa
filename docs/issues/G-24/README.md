# ~~G-24 (`P2`): `MagicMenu::UpdateList` Calls `AddTail` Instead of Vanilla `AddHead`, Reversing Spell Order & Mislabeling Spells Under `Lesser Power` (`MagicMenu.cpp:1127`)~~

| Field | Value |
|---|---|
| **ID** | `G-24` |
| **Domain** | Game Issue |
| **Category / Title** | Vanilla Byte-Match / UI (`MagicMenu::UpdateList`) |
| **Status** | ~~**MERGED ON `main` (PR #40 (`779d11b`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Changed `AddTail(pelem)` -> `AddHead(pelem)` at `MagicMenu.cpp:1127` matching `0x005B3524..0x005B3541` (`UI_LIST_ADDTAIL_REUSE = 0`); `b24 V#927` matches Retail `R#367` order (`Dragon Skin` under `Greater Power`, `Flare -> Heal Minor Wounds -> Minor Enervation` under `Spells`)

## Evidence & References

[PR #40](https://github.com/new-coke/viblivion/pull/40) (`fix/magic-menu-row-order`) / `b24` `V#927`

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-24 (`P2`): `MagicMenu::UpdateList` Calls `AddTail` Instead of Vanilla `AddHead`, Reversing Spell Order & Mislabeling Spells Under `Lesser Power` (`MagicMenu.cpp:1127`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Vanilla Byte-Match / UI (`MagicMenu`)*
- **Status:** **OPEN UPSTREAM — [PR #40](https://github.com/new-coke/viblivion/pull/40) (`fix/magic-menu-row-order`, `b24`/`b27`/`b28` Verified)**
- **Root Cause (`file:line`):**
  - `Tile::AddChild` ([Tile.cpp:1144](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Interface/Tile.cpp#L1144)) inserts child tiles via `AddHead(this)`, and `MagicMenu::FilterFor()` ([MagicMenu.cpp:178-246](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Interface/Menus/MagicMenu.cpp#L178-L246)) iterates `pItemList->xChildren` backwards from `m_pkTail` to `m_pkHead`.
  - In [MagicMenu.cpp:1125-1127](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Interface/Menus/MagicMenu.cpp#L1125-L1127), when `MagicMenu::UpdateList()` reuses existing spell tiles (`if (pelem)`), it calls `pSiblings->Remove(pelem); pSiblings->AddTail(pelem);` instead of `pSiblings->AddHead(pelem);`.
  - Disassembly of retail `Oblivion.exe` 1.2.0416 (`MagicMenu::UpdateList` at `0x005B2B70`, specifically `0x005B3524..0x005B3541`) confirms vanilla links the reused tile at the head (`item->m_pkPrev = NULL`, `item->m_pkNext = m_pkHead`, `m_pkHead = item`), matching every sibling menu (`ContainerMenu.cpp:1438`, `InventoryMenu.cpp:1146`, `RechargeMenu.cpp:721`, `RepairMenu.cpp:1333`).
  - Because `AddTail` reverses `xChildren` on any subsequent `UpdateList()`, `FilterFor()` visits regular `Spells` (`itype = 4`) before `Greater Power` (`itype = 1`) in reverse alphabetical order (`Minor Enervation`, `Heal Minor Wounds`, `Flare`, then `Dragon Skin`), and lines `237–240` propagate `eUser2 = eUser3` (`-1.0f`), stamping the **`Lesser Power`** header over **`Spells`**.
- **Standalone In-Game Reproduction (`Oblivion64.exe` only):**
  1. Launch `Oblivion64.exe` (`origin/main @ f3128e1`) and load any save (or new game) on a character that knows at least one Greater Power (e.g., *Dragon Skin* / *Voice of the Emperor*) and multiple regular spells (e.g., *Flare*, *Heal Minor Wounds*).
  2. Open the Magic menu (`Tab` -> Magic tab), then trigger `MagicMenu::UpdateList()` a second time (close and reopen the menu, switch tabs, or click a sort column).
  3. On the `All` tab, regular spells appear in **reverse alphabetical order** under **`Lesser Power`** instead of **`Spells`**, with **`Greater Power`** pushed below them.
- **Differential QA Evidence (`s_wave2_services_progression_ui`):**
  - Retail `R#367` (`Greater Power -> Dragon Skin`, `Spells -> Flare / Heal Minor Wounds / Minor Enervation`): [retail_f06530.png](<artifacts_root>/golden/s_wave2_services_progression_ui/run_367/retail_f06530.png)
  - Viblivion `V#368`, `V#754` (`main-f3128e1`), & `V#827` (`b18`) (`Lesser Power -> Minor Enervation / Heal Minor Wounds / Flare`, `Greater Power -> Dragon Skin`): [V#368 vib_f06530.png](<artifacts_root>/artifacts/vib_run_368/vib_f06530.png), [V#754 vib_f06966.png](<artifacts_root>/artifacts/vib_run_754/vib_f06966.png), [V#827 vib_f06966.png](<artifacts_root>/artifacts/vib_run_827/vib_f06966.png).
- **Local Fix & Verification (`e9388bf`, No PR Opened):** Changed `pSiblings->AddTail(pelem)` -> `pSiblings->AddHead(pelem)` at `MagicMenu.cpp:1127` matching `0x005B3524..0x005B3541` (`UI_LIST_ADDTAIL_REUSE = 0`). Verified in `b24` `V#927` (`f06966`): `Greater Power -> Dragon Skin`, `Spells -> Flare -> Heal Minor Wounds -> Minor Enervation` matches Retail `R#367` identically ([09_g24_magic_menu_order.png](<artifacts_root>/artifacts/resolution_evidence/09_g24_magic_menu_order.png)).

---
