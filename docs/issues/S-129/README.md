### Classification
- **Domain:** Game Issue — Vanilla engine bug (`AI/Container/LeveledList`, `BUFFER_ARITHMETIC` / `RAW_PTR_LIFETIME`, `PB-004`)
- **PR Relation:** `NONE`

### Root Cause
`Actor::AddDeathItems` (`src/Oblivion/AI/Actor.cpp:9392-9419`) contains three interacting defects:
1. `ContainerObject* pcont = tempcont.objectList.m_item;` (`:9392`) is never updated to `pList->GetItem()` inside the `tempcont.objectList` loop, applying item #0's `TESScriptableForm` script and `i_count` to all subsequent death items.
2. In the `if (pScript)` branch, `AddObjecttoContainer(pItem, pExtra, 1)` is placed outside `for (UInt32 n = 0; n < (UInt32)pcont->i_count; n++)`, overwriting and leaking `i_count - 1` `ExtraDataList` allocations and adding only 1 item.
3. `TESContainer::MultiplyContainerCounts` (`TESContainer.cpp:360`) multiplies `SInt32 pcont->i_count *= aiMult` without clamping; nested `LVLI` counts (e.g. `50000 * 50000`) overflow negative and wrap `(UInt32)pcont->i_count` to `>= 2.1B` heap allocations on death.

### Standalone Reproduction (`Oblivion64.exe`)
1. Load a minimal `.esp` giving a test NPC a nested `LVLI` death item (`50000` x `50000` scripted item).
2. Target the NPC in `Oblivion64.exe` console and run `kill`.
3. Observe deterministic process hang / OOM in `Actor::AddDeathItems`.

### Recommended Fix
Bind `ContainerObject* pcont = pList->GetItem();` per iteration, guard `pcont->i_count <= 0`, move `AddObjecttoContainer(pItem, pExtra, 1)` inside the per-copy allocation loop, and clamp `MultiplyContainerCounts` against `SInt32` overflow.

- **Audit Unit / Packet:** `AU-1C-2-1` / `PKT-w71c2b-02` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
