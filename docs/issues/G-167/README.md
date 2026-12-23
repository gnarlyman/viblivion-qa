# G-167: `HighProcess::RemoveHeadTrackTarget` never clears `EXTRA_HEAD_TRACK_TARGET` (UAF in `ExtraDataList::SaveGame`)

| Field | Value |
| --- | --- |
| **ID** | `G-167` (promoted from [`S-4`](../S-4/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Raw Pointer Lifetime & Save (Vanilla defect) |
| **PR Relation** | **`OVERLAPS_OPEN_PR(#144)_STILL_PRESENT`** — empirically reproduced crashing identically on PR `#144` Build `#349` |
| **Status** | **FIX PR OPEN ([`gnarlyman/viblivion#47`](https://github.com/gnarlyman/viblivion/pull/47)) — Runtime-confirmed on `origin/main` @ `81c0ecd` (Build `#355`), PR `#144` (Build `#349`), and `fork/main` @ `515fed2`; verified fixed on `da91054`** |
| **Root Cause** | `src/Oblivion/AI/ProcessLists.cpp:3573-3576`; `src/Oblivion/AI/HighProcess.cpp:1122-1133`; `src/TESShared/ExtraDataList.cpp:1141-1150` |

## Evidence

| Build | Run | Guard Heap | Exit Code | Dump | Fault Site |
| --- | --- | ---: | --- | --- | --- |
| `#355` (`origin/main` `81c0ecd`) | `vib_run_13797` | `1` | `0xC0000005` | `E:\ViblivionQA\dumps\Oblivion64.exe.22280.dmp` (`6.0 GB`) | `ExtraDataList.cpp:1147` (`rva+0x881b9`, read `0x199503b4f80`) |
| `#349` (PR `#144` `ad41d0b`) | `vib_run_13799` | `1` | `0xC0000005` | `E:\ViblivionQA\dumps\Oblivion64.exe.6104.dmp` (`6.0 GB`) | `ExtraDataList.cpp:1147` (`rva+0x881e9`, read `0x29f9127af80`) |

- **Symbolized Stack (`#355`, frame `449`):**
  - `rva+0x881b9` `ExtraDataList.cpp:1147`
  - `rva+0x17149b` `TESObjectREFR.cpp:4614`
  - `rva+0x3a10a7` `MobileObject.cpp:196`
  - `rva+0x333478` `Actor.cpp:3417`
  - `rva+0xe5b21` `TESSaveLoadGame.cpp:1030`

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

Launch `Oblivion64.exe` with page heap enabled (`TES4_GUARD_HEAP=1` or equivalent OS page heap so the freed `0xFFxxxxxx` item faults deterministically on read), load any save, open the console (`` ` ``), and run:
```
player.moveto 00185FE1
player.PlaceAtMe 0001C6D1 1 60 0
```
Note the spawned `Iron Cuirass` FormID (`<item>`, e.g. `FF0008FE`), then run:
```
prid 00185FE1
Look <item>
prid <item>
Activate player
coc TestingHall
pcb
save s4_uaf
```
- **Actual result:** Immediate `0xC0000005` read access violation at `ExtraDataList.cpp:1147` during `save s4_uaf` on both `origin/main` and PR `#144` (which only fixes `SetHeadTrackTargetExtra(0)` null allocation, leaving this UAF intact).

## Proposed Fix

Scrub `EXTRA_HEAD_TRACK_TARGET` matching `deletedRef` across all process lists (`0..3`) during reference teardown.
