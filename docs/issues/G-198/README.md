# G-198: `MiddleHighProcess::GetFurnitureMarkerID` Out-of-Bounds Read (`0xFF`) & Unresolved Unloaded-3D Furniture Marker

| Field | Value |
| --- | --- |
| **ID** | `G-198` (dump recovered via [`H-517`](../H-517/README.md)) |
| **Found by** | **AI Play** — live `0xC0000005` crash during autonomous session `life_01_008` (35 decisions in, Build 359 `main-4b5297a`) while walking west into `LeyawiinCathedral` (`0000613D`) toward Deeh (`0000932B`) |
| **Domain** | Game Issue (`viblivion`, original Oblivion bug) / AI & Furniture Marker Lifetime |
| **Severity** | `HIGH` (crash when `aMarks + 255 * 16` crosses an unmapped page; silent OOB heap read + broken sit/sleep transition otherwise) |
| **PR Relation** | `FIX_PR_OPEN` — [`gnarlyman/viblivion#75`](https://github.com/gnarlyman/viblivion/pull/75) (`b94645ec`) |
| **Status** | **FIX PR OPEN ([`gnarlyman/viblivion#75`](https://github.com/gnarlyman/viblivion/pull/75)) — Deterministically reproduced before fix (`0xC0000005` under `VIBLIVION_GUARD_HEAP=1`; OOB read `156.0000` + `GetSleeping = 0.0000` under default heap) and verified fixed (`PASS 2/2` under both)** |
| **Crash Dump** | `F:\ViblivionQA\dumps\kept\life_01_008\Oblivion64.exe.29792.dmp` (`0xC0000005` at `Oblivion64.exe+0x390b42`, `MiddleHighProcess.cpp:1452`) |

## Summary & Root Cause

Original Oblivion bug — Retail `1.2.0416` (`reoblivion2` `0x004DBAE0`, `0x00654EA0` `BYTES_MATCH`, `0x00635F10`, `0x00652A20`, `0x00650030`) has the identical behavior:

1. **Unloaded-3D fallback returns `0xFFFFFFFF`:** When an actor starts traveling toward furniture whose NIF 3D is not currently loaded, `TESObjectREFR::GetClosestFreeMarker()` (`src/TESShared/TESObjectREFR.cpp:6790-6798`) returns `true` with `{Pos = ref.Pos, sHeading = 0, cNumber = 0}` and `aiOutMarkerIndex = 0xFFFFFFFF`.
2. **Truncation to `0xFF` bypasses `0x7F` sentinel checks:** `MiddleHighProcess` and `HighProcess` store `(UInt8)inum` into `cCurrentFurnitureIndex = 0xFF` (`255`), while every "no marker" check tests `cCurrentFurnitureIndex == 0x7F` (`127`).
3. **OOB read & broken transition once 3D loads:**
   - When cell streaming attaches the furniture's 3D and the actor reaches it (` TESPackage::IsActorAtLocation` within `iRadius = 20`), `MiddleHighProcess::SitOrSleep()` runs with `cCurrentFurnitureIndex == 0xFF` and placeholder `FurnitureMarker.cNumber == 0`.
   - `TESFurniture::IsSleepMarker(0)` (`(0 - 1) <= 9u`) returns `true` even on chairs, calling `ProcessRemoveWorn()` erroneously.
   - `LoadDynamicIdle` -> `TESIdleManager::GetIdleToPlay` -> `GetFurnitureMarkerIDConditionFunction` -> `MiddleHighProcess::GetFurnitureMarkerID()` (`src/Oblivion/AI/MiddleHighProcess.cpp:1445-1457`) checks `cCurrentFurnitureIndex != 0x7F` without checking `< pmarkdata->QNumMarks()` (unlike `FinishInitLoadGame` at `:4589, 4638`), indexing `pmarkdata->aMarks.GetAt(255)` (`+4,088` bytes past `aMarks.m_pBase`).
   - Even if guarded to return `0`, none of the 29 `GetFurnitureMarkerID` idles in `Oblivion.esm` match `0` (beds `1..2`, bedrolls `3..4`, chairs `11..14`), so `SitOrSleep()` aborts and leaves `cCurrentFurnitureIndex == 0xFF`.

## What the `life_01_008` Dump Shows

- **Worldspace & cell correction:** Bedroll `00015D95` (`FURN 0001D5BF BedrollSideEntry`, `SleepingMat01.NIF`, `MNAM = 0x80000001`) is in `LeyawiinWorld` (`0001C31B`) persistent cell `00007AAA` / runtime exterior grid cell `0000611D` (`(20, -34)`), not `Tamriel`.
- **Sequence in `life_01_008`:** After returning from Telepe to East Leyawiin (`(23, -35)`, `uGrids = 21..25`) past 22:00, Deeh (`0000932B`, `BeggarLeyawiinDeehTheScalawag`) began package `00015DD8` (`LeyawiinBeggarSleep01`) in `MiddleHighProcess` while cell `(20, -34)` had no 3D loaded, setting `cCurrentFurnitureIndex = 0xFF`. When the agent walked west across `X = 90112` into `0000613D` (`LeyawiinCathedral`, `(21, -35)`, player pos `(89034.05, -139554.14, 305.10)`), border streaming attached `00015D95`'s 3D and promoted Deeh to `HighProcess` at `(85832.83, -137917.25, 264.34)` (`19.20 < 20.0` units from `00015D95`).
- **Fault address:** `pmarkdata->aMarks.m_pBase = 0x248fedc3330` (`2` marks); `GetAt(255)` read `0x248fedc3330 + 255 * 16 + 8 = 0x248fedc4328` (`rcx = 0x1FE`) across unmapped page `0x248fedc4000`.

## Fix (`gnarlyman/viblivion#75`, commit `b94645ec`)

All changes are guarded under `#ifdef VIBLIVION` (`+56/-0` across 3 files):

- `src/Oblivion/AI/MiddleHighProcess.cpp`:
  - `GetFurnitureMarkerID()` (`:1449-1453`): Guard `this->cCurrentFurnitureIndex < pmarkdata->QNumMarks()` before `aMarks.GetAt(...)`.
  - `SitOrSleep()` (`:4291-4310`): When `!cSitSleepState`, furniture 3D is loaded, and `cCurrentFurnitureIndex >= 0x7F` (excluding feeding / package `0x1B`), re-query `GetClosestFreeMarker()` before `IsSleepMarker()` and `LoadDynamicIdle()`, resetting cleanly to `SIT_SLEEP_NORMAL` / `0x7F` if no marker is free.
  - `ProcessTravel()` (`:5613-5630`): Resolve `GetClosestFreeMarker()` on the `pPlayer->IsSleepingorResting()` fast path when `cCurrentFurnitureIndex >= 0x7F && pRef->Get3D()`.
- `src/Oblivion/AI/HighProcess.cpp`:
  - `ProcessTravel()` (`:6743-6750`) & `ProcessActivate()` (`:7127-7133`): Re-resolve `GetClosestFreeMarker()` when `cCurrentFurnitureIndex == 0xFF` and furniture `Get3D()` is now non-null.
- `src/TESShared/TESObjectREFR.cpp`:
  - `SetMarkerUsed()` (`:5573-5576`): Early-return when `aiMarkerIndex >= 30` so `0x7F`/`0xFF` never calls `AddChange(CHANGE_OBJECT_EXTRA_FURNITURE_MARKER)` or attaches an empty `ExtraUsedMarkers`.

## Standalone Reproduction (`Oblivion64.exe` only)

Works from any save or a new game (`fw 00038EEE` clears rain so Deeh's rain-shelter package `00071D74 LeyawiinBeggarRainTree` does not preempt `00015DD8 LeyawiinBeggarSleep01`, and `player.moveto 00015D95 0 -180 0` keeps the player capsule out of the 20-unit furniture arrival sphere):

<details>
<summary>Standalone <code>@repro</code> script: <code>furniture_marker_255_oob.txt</code> (expand, click Copy, then press <code>Ctrl+V</code> in console or run <code>repro &lt;path&gt;</code>)</summary>

```text
@repro Furniture marker index 255 OOB read in MiddleHighProcess::GetFurnitureMarkerID
@fps 60
set GameHour to 12
player.moveto 00015D95 0 -180 0
@wait load
fw 00038EEE
0000932B.moveto 00015D95 -40 -40 5
0000932B.evp
@wait 1s
00015D95.disable
@wait 1s
set GameHour to 23
0000932B.evp
@wait 0.2s
00015D95.enable
@wait 6s
@print 0000932B.GetFurnitureMarkerID
@print 0000932B.GetSleeping
@expect 0000932B.GetFurnitureMarkerID == 3
@expect 0000932B.GetSleeping >= 2
```

</details>

## Verification Evidence

- **Before fix (`main-4b5297a`, Build 359):**
  - 3D-loaded control (without `disable`/`enable`): `PASS (2/2)` (`GetFurnitureMarkerID = 3.0000`, `GetSleeping = 2.0000`).
  - `VIBLIVION_GUARD_HEAP=1`: `exit 0xC0000005` (`3221225477`) at `Oblivion64.exe+0x390b42` (`MiddleHighProcess::GetFurnitureMarkerID`, `MiddleHighProcess.cpp:1452`).
  - Default heap: `FAIL (0/2)` — `0000932B.GetFurnitureMarkerID = 156.0000` (live OOB heap read), `0000932B.GetSleeping = 0.0000`.
- **After fix (`b94645ec`, [`gnarlyman/viblivion#75`](https://github.com/gnarlyman/viblivion/pull/75)):**
  - `VIBLIVION_GUARD_HEAP=1`: `exit 0`, `GetFurnitureMarkerID = 3.0000`, `GetSleeping = 3.0000`, `PASS (2 passed, 0 failed, 0 errors)`.
  - Default heap: `exit 0`, `GetFurnitureMarkerID = 3.0000`, `GetSleeping = 3.0000`, `PASS (2 passed, 0 failed, 0 errors)`.
  - Build, lint & merge check: `python -I toolchain/build_x64.py --link` (`0` failures), `python -I toolchain/tools/lint.py --base fork/main` (`0 problem(s) in 3 changed file(s)`), `git merge-tree --write-tree origin/main HEAD` (`0`).

![Deeh sleeping on bedroll 00015D95 after fix](fixed_deeh_asleep.png)
