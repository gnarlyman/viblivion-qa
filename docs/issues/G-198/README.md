# G-198: crash reading the marker of an actor's furniture

**Status:** OPEN. Cause known from the crash dump (2026-12-24). Seen once, not reproduced. No fix opened yet.

**Domain:** Game Issue / AI & Furniture. Probably in Retail too, where it stays silent (not tested).

| | |
|---|---|
| Build | 359 (`main-4b5297a`) |
| Found by | AI play, session `life_01_008`, 35 decisions in, while the agent walked up to Deeh in Leyawiin |
| Windows says | `0xC0000005` at `Oblivion64+0x390b42`, 2026-12-24 04:12:12 |
| Function | `MiddleHighProcess::GetFurnitureMarkerID`, `MiddleHighProcess.cpp:1452` |
| Dump | `F:\ViblivionQA\dumps\kept\life_01_008\Oblivion64.exe.29792.dmp` |

## What the dump shows

- **Actor:** `0000932B`, Deeh. **Furniture:** `00015D95`, a bedroll (`BedrollSideEntry`) in Tamriel cell `00007AAA`.
- **Index:** `cCurrentFurnitureIndex` is `0xFF` (`rcx = 0x1FE`, twice 255). The memory looks like a list of two marks.
- The read is at `aMarks + 255 * 16 + 8`, 4 KB past the list. There the next page is not mapped.
- **Call path:** `HighProcess::Update` > `ProcessTravel` > `MiddleHighProcess::SitOrSleep` > `LoadDynamicIdle` >
  `TESIdleManager::GetIdleToPlay` > `TESCondition::IsTrue` > `GetFurnitureMarkerIDConditionFunction`.

## Cause

1. `TESObjectREFR::GetClosestFreeMarker` (`TESObjectREFR.cpp:6732`) is asked for a free mark of furniture whose 3D is
   not loaded. It answers `true` with `aiOutMarkerIndex = 0xFFFFFFFF`.
2. `HighProcess::ProcessTravel` stores that as `(UInt8)inum`, so 255, and sends the actor there.
3. "None" is `0x7F` everywhere. 255 passes every such check.
4. Once the 3D is there, the actor lies down. The sleep idle's condition asks for the marker, and
   `GetFurnitureMarkerID` calls `aMarks.GetAt(255)`.

`GetClosestFreeMarker` carries the addresses of the original functions, so the `-1` is most likely the original's.
On x86 the same read hits other heap memory nearly always and returns a random marker number.

## Suggested fix (not built, not tested)

In `GetFurnitureMarkerID`, return 0 when `cCurrentFurnitureIndex >= pmarkdata->QNumMarks()`. That is one line and
leaves the walk as it is. `SetMarkerUsed` and `GetMarkerUsed` get the same 255 and should be read for it as well.

The page first named `Actor.cpp:9257` as the caller and said there was no dump. Both were wrong: the dump lay in
the shared folder ([H-517](../H-517/README.md)).
