# NiBoolKey::GenInterp out-of-bounds read in NiStepBoolKey::Interpolate when fTime exceeds last key

| Field | Value |
| --- | --- |
| **Domain** | Game Issue (`viblivion`) / Original Gamebryo 2.0 Animation Keyframe Bounds |
| **Status** | **OPEN** — Discovered under `--guard-heap 1` during `G-226` testing on Build `#417` (`qa-live-rc14`) |
| **Crash** | `0xC0000005` reading guard page `0x1e7060d3004` at `Oblivion64.exe+0x5551af` (`NiStepBoolKey::Interpolate+0xf`), frame `311` |
| **Run / Dump** | `V#15556`, `F:\ViblivionQA\dumps\kept\vib_run_15556\Oblivion64.exe.16800.dmp` |
| **Found While Testing** | `G-226` / `S-46` (unrelated pre-existing Original Gamebryo bug; not included in `gnarlyman/viblivion#125`) |

## Call Stack (`V#15556`)

1. `NiStepBoolKey::Interpolate+0xf` (`src/Gamebryo2.0/CORELIBS/NiAnimation/NiStepBoolKey.cpp:53`)
2. `NiBoolKey::GenInterp+0x167` (`src/Gamebryo2.0/CORELIBS/NiAnimation/NiBoolKey.cpp:78`)
3. `NiBoolInterpolator::Update`
4. `NiPSysEmitterCtlr::Update+0x353` (on `OblivionArchGate01.NIF`)

## Root Cause

Unlike `NiFloatKey::GenInterp` (which clamps `fTime` to `[pkKeys[0].GetTime(), pkKeys[uiNumKeys - 1].GetTime()]`), `NiBoolKey::GenInterp` (`NiBoolKey.cpp:62-77`) does not clamp `fTime` when called directly from `NiBoolInterpolator::Update`. When `fTime > pkKeys[uiNumKeys - 1].GetTime()`, the search loop exits with `uiNextIdx == uiNumKeys` and passes `pkKey1 = pkKeys->GetKeyAt(uiNumKeys, ucKeySize)` (one element past the end of the key array) to `NiStepBoolKey::Interpolate`, which unconditionally reads `pStep1->GetBool()` (`0xC0000005` on guard-page heap).

## Standalone Reproduction Steps (`Oblivion64.exe` only)

1. Launch `Oblivion64.exe --guard-heap 1` (or `VIBLIVION_GUARD_HEAP=1`).
2. From any save or new game, run:
   - `coc WeyeExterior`
   - `player.PlaceAtMe 00091C9C 1 500 0` (spawns an Oblivion Gate using `OblivionArchGate01.NIF`)
   - Wait ~3 seconds at 60 FPS (`repro_g226_gate_purge.txt` triggers `0xC0000005` at frame `311` on Build `#417`).

## Direction for a Fix

Clamp `fTime` (or guard `uiNextIdx >= uiNumKeys` / return `pkKeys[uiNumKeys - 1]` value) inside `NiBoolKey::GenInterp` before calling `Interpolate`, matching `NiFloatKey::GenInterp` semantics.
