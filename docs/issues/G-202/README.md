# G-202: Crash when an outdoor area loads and a character is taken out of the physics world

| Field | Value |
| --- | --- |
| **ID** | `G-202` |
| **Found by** | AI play, session `batch1_neutral_016` (Veyra), 2026-12-26 17:58 (local time) |
| **Domain** | Game Issue (`viblivion`) / Havok, background cell loading |
| **Severity** | `CRITICAL` (crash to desktop), intermittent |
| **Build** | 385, `715235c33aede68facabe5945f325f39ba0b177c` (`integration/obse-native-mods`) |
| **PR relation** | [gnarlyman/viblivion#89](https://github.com/gnarlyman/viblivion/pull/89), open there until it goes upstream |
| **Status** | **FIXED by [gnarlyman/viblivion#89](https://github.com/gnarlyman/viblivion/pull/89), in build 392.** Clean on build 388, 389: `V#15043`, `V#15051`, and the save of `batch1_neutral_016` (`V#15042`). The crash and its direct cause are proven from the dump. |

## What happens

Veyra walks through the mountains north of Bruma. The game loads the next outdoor area and crashes, 12 minutes into the session.

## Proven from the dump

Access violation (`0xC0000005`) at `Oblivion64.exe+0x530eff` (build 385), reading address `0x20`, on a loader thread:

```text
hk3AxisSweep::removeObject +0x7f                   hk3AxisSweep.cpp:724
hkWorldOperationUtil::removePhantomBP              hkWorldOperationUtil.cpp:289
hkWorld::removePhantom                             hkWorld.cpp:488
bhkWorld::Remove                                   bhkWorld.cpp:1733
bhkCharacterController::SetWorld                   bhkCharacterController.cpp:2421
MobileObject::DetachCharController                 MobileObject.cpp:645
MobileObject::DetachHavok                          MobileObject.cpp:238
TESObjectREFR::Set3D                               TESObjectREFR.cpp:3675
TESObjectCELL::AddReference                        TESObjectCELL.cpp:5205
TESWorldSpace::LoadCell                            TESWorldSpace.cpp:2577
ExteriorCellLoaderTask::Run                        ExteriorCellLoader.cpp:465
BSTaskManagerThread<__int64>::ThreadUpdate         IOManager.cpp:101
```

**The loader thread has no Havok memory of its own.** `removeObject` needs a small buffer and asks `hkThreadMemory::getInstance()` for it. The instance is kept per thread (`__declspec(thread) s_instance`), and here it is null: the crashing instruction reads `m_stack.m_current` at `null + 0x20` (`rcx = 0`).

`hkThreadMemory.h` has two versions of `getInstance()`:

- Most code falls back to `s_generalInstance` when the thread has none.
- Code built with `HK_THREAD_MEMORY_NO_FALLBACK` (hkinternal and hkserialize, so also `hk3AxisSweep.cpp`) uses `s_instance` without a check.

Only the thread that runs `bhkWorld::InitSystem` gets an instance. `hkBaseSystem::initThread` exists, but nothing calls it for the loader threads.

**The character:** `NardhilRef` (`0004D83D`), an NPC near Bruma who is always loaded in memory and travels. He still had 3D and a physics body when the area he belongs to was loaded in the background. For a character in an area that is not attached yet, `TESObjectCELL::AddReference` calls `Set3D(0)` at once, on the loader thread.

## Suggested fix

1. Give each loader thread its own Havok memory: `hkBaseSystem::initThread(new hkThreadMemory(...))` at the start of `BSTaskThreadProc`, `clearThreadResources()` at its end.
2. Check the lock as well: the loader thread changes the broad phase here, while the main thread may be stepping the same world. `SetWorld` calls `MarkForWrite()`. Whether that keeps the step out was not checked.

Falling back to `s_generalInstance` in hkinternal would stop this crash, but several threads would then share one stack without a lock.

## Reproduction (`Oblivion64.exe` only)

No reliable steps yet. It needs a travelling character that still has 3D when its area is loaded in the background.

1. Load a save outdoors near Bruma, or use `coc Bruma` and leave through a gate.
2. Find Nardhil with `prid 0004D83D` and `moveto player`, so that he has 3D.
3. Walk away from him and back again several times, two or three areas far, so that his area is unloaded and loaded.

The steps follow from the stack above. They have not been tried.

Save to start from: `E:\ViblivionQA\ai_sessions\_nodes\batch1_neutral_016_t03265\save.ess`

## Evidence

- **Dump, full memory (1.78 GB):** `F:\ViblivionQA\dumps\kept\batch1_neutral_016\Oblivion64.exe.3424.dmp`
- **Exe and symbols:** `E:\ViblivionQA\builds\obse-wave4-unified-fixes-v6\Oblivion64.exe`
- **Stack again:** `.\.venv\Scripts\python.exe tools\symbolize_dmp.py <dump> <pdb>`
- **Session:** `E:\ViblivionQA\ai_sessions\batch1_neutral_016`, last position `(-69951, 99656, 14468)` in cell `00000852`

## Not yet known

- Whether Retail can do the same. The code is the original game's, so it may be an original bug that faster loading makes more likely.
- How often it happens: once in about 2 hours of play by three characters on build 385.
