# {ID}: Crash and >1 GB scene-graph leak after 65,535 moving sounds (NiObjectGarbage 16-bit NiTArray overflow)

**Classification:** Game Issue (viblivion), Original Oblivion 1.2 PC bug / 16-bit `NiTArray` overflow + unbounded retention leak.
**Build:** #406 (`qa-live-rc7`, `integration/qa-live` `91b602a3`). Also present on `new-coke/viblivion:main` (`4b5297a4`).

## What happens
After ~2h 33m of continuous play in `batch1_good_128` (`PID 8912`, 195 cell loads, frame `527,265`), the game hits an access violation (`0xC0000005`) inside `NiTArray<NiPointer<NiAVObject>>::SetSize+0x136` (`Oblivion64.exe+0x1409d6`). Prior to crashing, memory climbs steadily above 2 GB while Win32 handles remain flat (`812-818`).

## Symbolized Minidump Evidence
Dump: `F:\ViblivionQA\dumps\kept\batch1_good_128\Oblivion64.exe.8912.dmp` (`E:\ViblivionQA\builds\qa-live-rc7\Oblivion64.pdb`)
- **Exception:** `tid=33108`, `0xC0000005` reading `0xFFFFFFFFFFFFFFFF` (`Rdi = 0x8804B29FB854D629`, `lock xadd [rdi+8], -1`).
- **Faulting RIP:** `Oblivion64.exe+0x1409D6` — `NiTArray<NiPointer<NiAVObject>>::SetSize+0x136` (`src/Gamebryo2.0/CORELIBS/NiMain/NiTArrayImpl.h:61`).
- **Callstack:**
  - `Main::OnIdle` (`Main.cpp:2949`)
  - `AudioManager::UpdateAudio` (`AudioManager.cpp:4133`)
  - `AudioManager::DeleteTESGameSound` (`AudioManager.cpp:1475`)
  - `NiObjectGarbage::Add` (`NiObjectGarbage.cpp:60`)
  - `NiTArray<NiPointer<NiRefObject>>::SetSize` (`NiTArrayImpl.h:61`)
- **Live global `NiObjectGarbage::ObjectGarbageA` (`0x00007FF6E8924FE8`) at crash:**
  `m_pBase = 0x0000016E15FF4368`, `m_usMaxSize = 0`, `m_usSize = 65535`, `m_usESize = 65535`, `m_usGrowBy = 1`.

## Root Cause
In Oblivion 1.2 PC (`!defined(XENON)`), `AudioManager` (`StopMovingSounds`, `DeleteTESGameSound`, `PurgeMovingSounds`, `UpdateMovingSoundLocations`) appends finished moving-sound `NiAVObject` pointers to `NiObjectGarbage::ObjectGarbageA` (`NiTArray<NiPointer<NiRefObject>>`), but `NiObjectGarbage::Update()` was compiled `#ifdef XENON` only. Nothing drains `ObjectGarbageA` on PC until game exit (`ClearAll`), causing:
1. Unbounded retention of up to 65,535 dead scene-graph subtrees (>1.1 GB leaked RAM in multi-hour play).
2. `O(N^2)` reallocation because `m_usGrowBy == 1`.
3. On the 65,536th moving sound, `SetSize(65536)` truncates `m_usMaxSize = static_cast<unsigned short>(65536) = 0`, allocates `new T[0]`, and copies 65,535 `NiPointer`s over unallocated heap garbage (`0xC0000005`).

## Related
- Work order Ticket #16 (`crash:b406:oblivion64.exe+0x1409d6`).

## Seen live in the running soak games (2026-12-29 21:40 MST, build #406)
`NiObjectGarbage::ObjectGarbageA` read from the memory of the three running games (`Oblivion64.exe+0xd44fe8`, read only). In each one `m_usMaxSize == m_usSize == m_usESize` and `m_usGrowBy == 1`, so nothing has ever been drained:

| Career | PID | Uptime | Held sounds | Per hour | 65,535 reached at about |
| :-- | :-- | :-- | :-- | :-- | :-- |
| `batch1_neutral` | 32020 | 3.18 h | 38,852 | 12,200 | 23:50 |
| `batch1_knight` | 31688 | 3.18 h | 33,593 | 10,600 | 00:40 |
| `batch1_good` (new process after the crash) | 4944 | 0.25 h | 5,175 | 20,700 | 00:35 |

The times assume an even rate; fights and open country make more sounds. Without a fix every game falls after roughly 3 to 6 hours of play. The same counter is a direct check of a fix: it has to go back down in a running game.
