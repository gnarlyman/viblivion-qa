# G-170: `ReadGlobals` `UInt32 dataLen` underflow causes ~3.82B-iteration hang on truncated `GLOB` co-save chunk

| Field | Value |
| --- | --- |
| **ID** | `G-170` (promoted from [`S-17`](../S-17/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Save & Serialization (OBSE) |
| **PR Relation** | **`OVERLAPS_OPEN_PR(#71)_STILL_PRESENT`** — PR `#71` does not modify `ReadGlobals` |
| **Status** | **OPEN — Runtime-confirmed hang on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/OBSE/InternalSerialization.cpp:117-148`; `src/OBSE/Serialization.cpp:299-309`; `src/OBSE/Hooks_Gameplay.cpp:56-79` |

## Evidence

- **Run:** `vib_run_13813` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 0`, `status=timeout`, `wall_seconds=46.2 s`)
- **Result:** Main thread froze solid at frame `182` (`0.0` FPS from `13.3 s` to `40.5 s`) immediately after `load s17_glob` quest checks, inside `Core_LoadCallback` -> `ReadGlobals` (underflowing `UInt32 dataLen`: `3 - 8 = 0xFFFFFFFB`, spinning ~3,817,748,708 iterations).
- **Control:** The identical base save `weye.ess` (without the truncated `GLOB` chunk) loaded in `0.301 s` at startup in the same run (`101.715` -> `102.016`).

## Standalone Reproduction (`Oblivion64.exe` only)

1. Generate the paired test save + co-save using [`repro/build_s17_obse.py`](repro/build_s17_obse.py) from any existing `.ess` + `.obse` pair containing a `GLOB` chunk (replaces the `GLOB` chunk payload with 4 zero bytes `00 00 00 00` so CPU hangs without flooding `obse.log`):
   ```
   python build_s17_obse.py <base.obse> <base.ess> <Saves_dir>
   ```
2. Copy `s17_glob.ess` and `s17_glob.obse` into `Documents\My Games\Oblivion\Saves\` and launch `Oblivion64.exe`.
3. Load any save (or start a new game), open the console (`` ` ``), and run:
   ```
   load s17_glob
   ```
4. **Actual result:** `Oblivion64.exe` hangs on the loading frame spinning CPU inside `ReadGlobals` (and accumulates uninitialized stack `double` garbage into `s_pcSpeedModifier`).

## Proposed Fix

Verify `ReadRecordData(&globId, sizeof(globId)) == sizeof(globId)` and `dataLen >= sizeof(double) && ReadRecordData(&mod, sizeof(mod)) == sizeof(double)` before decrementing `dataLen` or applying modifiers.
