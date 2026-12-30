# Crash while loading a save: a SpeedTree instance is missing from its parent's instance list

**Class:** Game Issue / Stability / Threading (SpeedTree). Not a harness fault. Crash while loading a save in a game that had been running for 8 hours.

**Seen once:** `batch1_good_167`, build 407 (`qa-live-rc8`, `e5b97360`), 2026-12-30 05:52:53, exit code `0xC0000005` at `Oblivion64.exe+0x92111e`. It was the 35th save loaded in that game process (PID 24248, up since 2026-12-29 21:52).

**Dump:** `F:\ViblivionQA\dumps\kept\batch1_good_167\Oblivion64.exe.24248.dmp`

## Stack
```
memcpy (memmove of vector::erase)
CSpeedTreeRT::~CSpeedTreeRT        SpeedTreeRT.cpp:658
BSTreeModel::~BSTreeModel
BSTreeNode::~BSTreeNode
TESObjectREFR::Set3D
TESObjectCELL::ClearReference3D
TESDataHandler::UnloadCell
TES::Revert
TESSaveLoadGame::LoadGlobalData
TESSaveLoadGame::LoadGame
```

## What the dump shows
| | |
|---|---|
| Tree being destroyed | `0x2d010e667f0`, an instance of `0x2d023381c80` |
| Is it in the parent's `m_vInstances`? | **No** |
| `m_vInstances` | 428 entries, one of which (`0x2d010e673f0`) is no longer an instance of this tree |
| `*m_pInstanceRefCount` after the decrement | 428 = the parent + 427 live instances, which is right |

`find` returns `end()`. `st_assert(iFind != end())` does nothing in a release build. `erase(end())` then calls `memmove` with a size of -8 and reads past the heap block.

One lost `erase` (the stale entry) and one lost `push_back` (this tree), with a correct count, are what unsynchronised changes of the same `std::vector` leave behind. The damage was done some time before the load.

## Likely cause
- `BSTreeModel::InitAsInstance` calls `MakeInstance()` (`m_vInstances.push_back`) under `g_kTreeModelLock`, also for trees that are built in the background.
- `BSTreeModel::~BSTreeModel` runs `~CSpeedTreeRT` (`m_vInstances.erase`, `--*m_pInstanceRefCount`, `m_vUniqueTrees.erase`, `--m_uiAllRefCount`) with **no lock**.

The race itself is inferred from the source and the state of the list. It was not caught in the act. The decompiled original has the same lock on one side only, so retail may have this bug too (not tested).

## Suggested fix
Guard the lists and counters on both sides with one lock: either take `g_kTreeModelLock` around the runtime's destruction in `~BSTreeModel`, or put a lock in `CSpeedTreeRT` around the constructor's and destructor's changes to them. In addition, skip the `erase` when `find` returns `end()`.

## Reproduction
No reliable steps yet. What led to it: one game process, 35 saves loaded in it, with long walks through wooded exterior cells in between.
