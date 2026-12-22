# S-162: HighProcess::ProcessClearMountPosition multiplies uninitialized stack NiPoint3 dir on DidPathingFail, poisoning pHorsePoint and starving fTalkTimer recovery

| Field | Value |
|---|---|
| **ID** | `S-162` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
Gamebryo's `NiPoint3::NiPoint3()` default constructor (`src/Gamebryo2.0/CORELIBS/NiMain/Win32/NiPoint3.inl:67-70`) has an empty body and leaves `x`, `y`, and `z` uninitialized. `HighProcess::ProcessClearMountPosition` (`src/Oblivion/AI/HighProcess.cpp:3087-3131`, dispatched from `HighProcess::Update` `case 39` at `:8152-8154`) declares `NiPoint3 dir;` at line `3089`, never initializes it on any path, and evaluates `offset = dir * 1000.0f;` at line `3111` whenever `bCompleteMovement && !apActor->IsMountPointClear() && DidPathingFail()`. The resulting stack-garbage / `NaN` / `+/-Inf` vector is stored in `this->pHorsePoint` (`:3124`) and passed to `SetupPathFinding` (`:3125`). Because `this->fTalkTimer += appTimer.GetSeconds()` (`:3129`) only executes when `SetupPathFinding` returns `true`, `NaN` or out-of-world stack floats that cause `SetupPathFinding` to fail also starve `fTalkTimer`, defeating the `fTalkTimer > 12.0f` recovery snap (`:3090-3096`).

## Chronological Witness (`T0..Tk`)
- **T0 (`HighProcess.cpp:8152-8154` -> `3089`):** Horse enters procedure `39` (`ProcessClearMountPosition`); `NiPoint3 dir` retains raw x64 stack bytes.
- **T1 (`HighProcess.cpp:3107-3116`):** On `DidPathingFail()`, `pointB = actloc + dir * 1000.0f` computes garbage / `NaN` coordinates.
- **T2 (`HighProcess.cpp:3124-3130`):** `pHorsePoint` is overwritten with `pointB` and `SetupPathFinding` rejection prevents `fTalkTimer` from reaching the `12.0f` recovery threshold.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Box a horse into an obstructed corner (`!IsMountPointClear()`) where escape pathing fails, trigger clear-mount procedure `39`, and monitor `<horseRef>.GetCurrentAIProcedure` over `20` seconds in `Oblivion64.exe` to observe stuck procedure `39` past `12` seconds or wild off-grid target coordinates.

## Proposed Fix & Ripple Surface
- Cross-check retail `Oblivion.exe` (`reoblivion2`) disassembly for `HighProcess::ProcessClearMountPosition` to restore the intended `dir` vector initialization if omitted during decompilation, or initialize `dir` deterministically (e.g. unit heading/random offset) if uninitialized in vanilla as well.

- **Audit Unit / Packet:** `AU-1C-4-3` / `PKT-w81c4hpa-06` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
