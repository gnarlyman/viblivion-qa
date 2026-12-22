# S-42: Untracked `QueuedMagicItem` Executes `MagicItem::FinishedLoading()` on `IOManager` Thread (Raw `MagicItem*` UAF & Unsynchronized Off-Thread `Preload`/`Unload`)

| Field | Value |
|---|---|
| **ID** | `S-42` |
| **Domain** | Game Issue (`viblivion`) / Lifetime & Concurrency |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `CONCURRENCY_LOCKFREE`, `RENDER_RESOURCE`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 verification** |

## Summary & Static Proof
`QueuedMagicItem` (`ModelLoader.h:1229-1231`, `ModelLoader.cpp:2713-2720, 4328-4337`) holds raw `MagicItem* pMagicItem` without registering in any cancellation map and calls `pMagicItem->FinishedLoading()` directly on `IOManager` worker thread `pThreads[0]` inside `CheckFinished()`. Deleting a dynamic `0xFFxxxxxx` `MagicItem` while child IO is pending causes an immediate UAF (`0xC0000005`), and unequipping any `MagicItem` before child IO completes causes `FinishedLoading()` (`MagicItem.cpp:436-441`) to run `Preload(1); Unload(1)` (`LoadFile` / `Model::~Model`) on `pThreads[0]` where `PauseIfNotInIOManagerThread()` returns `false`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Rapidly equip and immediately unequip uncached summon spells (`0003C413`, `0003C417`, `0003C419`) in a `@repro` loop with `pcb` under `--guard-heap 1`.

- **Audit Unit / Packet:** `AU-0-1-1` / `PKT-au011-06` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
