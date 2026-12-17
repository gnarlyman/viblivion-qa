# G-104 evidence: light lists edited by two threads at once during save loads (fork PR #30)

- **PR:** [`gnarlyman/viblivion#30`](https://github.com/gnarlyman/viblivion/pull/30), fix `c3e389a` (build 229), base upstream `main` `04cedf5` (build 164).
- **Domain:** Game Issue (`viblivion`), Rendering / Shader, thread race (original-engine race; viblivion makes it more likely).
- **What the fix does:** `TESSaveLoadGame::InitForms` sets `ShadowSceneNode::bEnableSSNCrit` while a save loads its models, so the clone thread (`TESObjectLIGH::GenDynamic` → `AttachLight`) and the main thread (`TES::AttachModel`) take `SSNCrit` before editing the per-material light lists.

## Why a detector build

The user-visible symptom is a crash (`0xC0000005` in `BSShaderLightingProperty::IsAttachedToLight`) about once in 150 save loads. That rate cannot give a 3/3 vs 0/3 verdict, so the verdict uses test-only detector builds (not for merge):

| Detector build | Commit | What it is |
|---|---|---|
| 267 | `f2e565c` | `main` `04cedf5` + detector |
| 268 | `ffa3f80` | fix `c3e389a` + the same detector |

The detector ([`g104_detector_base.patch`](../repro/g104_detector_base.patch), [`g104_detector_on_fix.patch`](../repro/g104_detector_on_fix.patch)) counts calls in which a second thread enters `BSShaderLightingProperty::AttachLight` while another thread is inside it, and holds each call for a 50 µs busy wait between the list read and the insert to widen the window. Per save load it adds the count to three INI settings that the script reads with `GetNumericINISetting`:
- `iG104Loads:Debug`: save loads that loaded models
- `iG104Overlaps:Debug`: overlapping `AttachLight` calls, summed
- `iG104OverlapLoads:Debug`: loads with at least one overlap

With the lock, a second thread cannot be inside `AttachLight` at the same time, whatever the wait; without it, it can.

## `@repro` script

[`../repro/g104_alt12.txt`](../repro/g104_alt12.txt):
- `coc ICMarketDistrict01`, `save G104Far`, then 6 × (`load weye`, `load G104Far`): 12 save loads that alternate between two places.
  - Reloading the save of the cell you stand in keeps the cell, and its lights are not attached again (the first try, `g104_reload12`, reloaded `weye` 12 times and saw 0 `AttachLight` calls after the first load: V#11765/V#11778/V#11789 on detector build 261, which had a 5 µs wait).
- Checks: `iG104Loads >= 12` (the detector is present and the loads ran) and `iG104Overlaps == 0` (no unlocked overlap).
- Run through `s_repro_idle_long` with `--shim --ini "General:sHarnessConsole=0.5:repro <script>"`, no `--weather-sync`.

| Build | Run | Verdict | Overlapping calls | Loads with overlap |
|---|---|---|---|---|
| base + detector 267 | V#11845 | **FAIL** | 554 | 6 of 13 |
| base + detector 267 | V#11860 | **FAIL** | 773 | 6 of 13 |
| base + detector 267 | V#11867 | **FAIL** | 259 | 5 of 13 |
| fix + detector 268 | V#11844 | **PASS** | 0 | 0 of 13 |
| fix + detector 268 | V#11861 | **PASS** | 0 | 0 of 13 |
| fix + detector 268 | V#11866 | **PASS** | 0 | 0 of 13 |
| `main` 164 (no detector) | V#11884 | FAIL on `iG104Loads` (setting absent), as intended | – | – |
| fix 229 (no detector) | V#11883 | FAIL on `iG104Loads` (setting absent), as intended | – | – |

- **Base fails 3/3, fix passes 3/3.** The 13 loads are the harness's main-menu load plus the script's 12. In the per-load logs, the overlaps come from the `G104Far` loads (the Market District exterior: 529 main-thread and 72 clone-thread `AttachLight` calls per load) and sometimes the main-menu load; the `weye` reloads after the first one make no `AttachLight` calls.
- The per-load detector logs are in `E:\ViblivionQA\scratch\g104\inst\g104_<pid>.log` (local).
- The two plain builds ran all 13 loads and exited normally (no crash, no hang).

## Scenario versus Retail

[`s_g104_saveload_loop`](../../../../scenarios/scripts/s_g104_saveload_loop.txt): four console `load weye` in a row, a shot after each. The race cannot be seen in a picture or on Retail (it is timing; the crash is about 1 in 150 loads), so this scenario is a no-change check: the save loads and the lit room after them must match Retail on `main` and on the fix.

Sweeps with `--shim --weather-sync --parallel-viblivion 1 --parallel-retail 1`, Retail golden R#11901:

| Build | Run | Result vs Retail | Headline | Visual | State |
|---|---|---|---|---|---|
| `main` 164 | V#11957 | NEAR_MATCH | 99.66% | 99.33% | 100.0% |
| fix 229 | V#11974 | NEAR_MATCH | 99.44% | 98.88% | 100.0% |

- Both builds load all four saves and match Retail; the fix changes nothing visible (the last load's shot differs from `main` in 0.08% of pixels by more than 8 levels).
- Reports: `E:\ViblivionQA\scratch\evid4\sweep_b164.json`, `sweep_b229.json` (local).

| Retail R#11901, frame 2168 (after load 4) | `main` 164 V#11957 | fix 229 V#11974 |
|---|---|---|
| ![](scn_retail_R11901_f2168.png) | ![](scn_main164_V11957_f2168.png) | ![](scn_fix229_V11974_f2168.png) |

## Earlier evidence (from the PR)

- Crash dump V#10781 (`Oblivion64.exe.15960.dmp`): the clone thread faulted in `IsAttachedToLight+0x48` on a list whose count was 1 but head was null, while the main thread was in `LoadQueuedPriority` with `bEnableSSNCrit = 0`; at dump time the list was valid again (another thread had changed it mid-read).
- 5 µs detector, one load per run: 10/36 runs with overlap on the base (232) vs 0/36 with the fix (233), V#11077–V#11118.

## Confidence: **Medium**

- **For High:** base fails 3/3 and the fix passes 3/3 on the same script; the verdict is an `@expect`; the root cause is in the crash dump and the detector log.
- **Against:**
  - The verdict is on a test-only detector build with a widened window, not on the crash itself. The crash rate with the fix is not measured (about 1 in 150 loads would need several hundred loads per side).
  - Retail cannot be compared: the race is in the original engine too, and the fix intentionally differs from Retail (it adds locking under `#ifdef VIBLIVION`). The scenario only checks that normal save loads look the same as on Retail.

## Remaining doubts

- The fix locks only during save loads. The same unlocked pattern exists in normal play when a light is cloned while the main thread attaches models (Retail too); not covered.
- The 50 µs wait changes timing on the detector builds; it makes overlaps more likely on the base but cannot create one under the lock.

## Standalone `Oblivion64.exe` steps

There is no standalone repro of the crash: it is a timing race (about 1 in 150 loads). The closest by hand:
1. Load any save, open the console and run `coc ICMarketDistrict01`, then `save G104Far`.
2. Run `load weye` (or any save in another place), then `load G104Far`, and repeat many times.
3. **Before the fix:** very rarely, the game crashes with an access violation just before the world appears. **After:** the light lists are locked during the load.

The `@repro` script above gives the verdict only on the detector builds; on a normal build its first check fails on purpose (the detector settings are absent).
