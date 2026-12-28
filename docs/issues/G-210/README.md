# Crash on quit: the path point marker is destroyed after its lock

**Classification:** Game Issue (`viblivion`), CRT exit teardown. Same family as [G-154](../G-154/README.md), different object: fork PR #40 does not cover it.
**Found:** 2026-12-28, build 399 (`qa-live-rc5`), AI play session `batch1_good_095`: normal stop after 34 minutes. Everything had been saved; no play was lost. Seen once.
**Ticket:** #14 (`crash:b399:ntdll.dll+0xfa7d`).

## Cause (read from the dump)

`0xC0000005` in `ntdll.dll+0xfa7d`, a write to `0x24`, while `EnterCriticalSection` runs on a deleted lock. Return addresses on the stack, inner to outer:

| RVA | Function |
|---|---|
| `0x5ab95e` | `NiGeometry::~NiGeometry+0x2e` (`NiGeometry.cpp:420`, `PropertyStateCrit.Lock()`) |
| `0x59aba4` | `NiTriShape` deleting destructor |
| `0x9450df` | exit destructor of `TESPathGridPoint::spPreferredPointTri` (`TESPathGridPoint.cpp:485`) |
| `0x878516` | CRT exit table, after `main` returned |

| Value in the dump | Content | Meaning |
|---|---|---|
| `NiAVObject::PropertyStateCrit` (`0x111eb00`) | `DebugInfo` 0 | the lock was already deleted by its own exit destructor |
| `TESPathGridPoint::iGridPointCount` (`0x10e9b00`) | **1** | the last path point was never counted out |
| `spPreferredPointTri` (`0x10e9b10`) | still set, object's reference count 0 | it is being destroyed at this moment |

`~TESPathGridPoint` releases both marker shapes only when `iGridPointCount` reaches 0. Here it stayed at 1, so the shapes lived until the CRT exit code, which had already deleted the lock their destructor needs.

## Not proven

Why the count was 1. Either a point leaked, or an update was lost: the counter is a plain `UInt32`, changed by separate load/add/store instructions (`0x180197`, `0x182156`), and points are also made as temporaries in `AStarGrid.cpp:189`/`206` and `TESObjectCELL.cpp:908`. Whether two threads really do this at once was not checked.

Retail was not compared. The source marks both the counter and the release rule as decompiled vanilla code, so vanilla may share this.

## Fix idea

Release `spNormalPointTri` and `spPreferredPointTri` explicitly in the normal shutdown, before `main` returns (as PR #40 does for the shader passes). That stops the crash whatever the count is. An atomic counter would be a separate step.

## Reproduction

None yet. It showed up once, on quit after a normal session; other quits on build 399 were clean.

## Evidence and a trap when reading it

- Dump: `F:\ViblivionQA\dumps\kept\batch1_good_095\Oblivion64.exe.3656.dmp`; symbols: `Oblivion64.pdb` of build 399.
- **This dump is one page off.** The file is 4,096 bytes longer than its memory list accounts for, and at the game's module (and all others checked after it) memory lies `0x1000` further on than listed. cdb therefore shows wrong code and wrong values there and gives no usable stack; its symbol names are right. The values above were read with that correction, checked against the code bytes of the exe.

## Resolution (2026-12-28)

- **Root Cause (confirmed):** `ExteriorCellLoader` constructs `TESPathGridPoint` on a background thread while main-thread `AStarGrid::GetLowestCostLoadedPoint` (`src/Oblivion/Pathfinding/AStarGrid.cpp:189, 206`) constructs/destroys stack-local `TESPathGridPoint` instances, racing non-atomic `iGridPointCount` and leaking `spNormalPointTri`/`spPreferredPointTri` past `NiStaticDataManager::Shutdown()`.
- **Fork PR:** [gnarlyman/viblivion#112](https://github.com/gnarlyman/viblivion/pull/112) (`fix/g210-pathgrid-static-shutdown`, `9b1b714d`, stacked on `#111`, labels `stack:threading-render,qa-soaking`, `lint` pass).
- **Verification:** Build `#402` (`pe_audit.ok: true`), `V#15479` (`repro_g210_tpg_quit.txt`, `exit_code: 0`, `clean_quit: true`, `0` dumps), `V#15478` (`s_look_around`, `11/11` shots). Also verified in `qa-live-rc6` Build `#404` (`V#15491` `tpg`+quit, `V#15490` `s_look_around`, `0` dumps).
- **Ticket:** #14 closed.
