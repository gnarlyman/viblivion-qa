# H-511 · A directory move through junctions emptied the game's Data subfolders

**Harness / QA Environment** · Restored on 2026-12-22. Preflight and junction guidance landed locally in `8b41251`. [G-190](../G-190/README.md) is closed as an installation issue.

## Incident and recovery

The static-audit relocation report identified a Robocopy move from the `static_audit_*` mod mirrors on E: to D: at approximately 04:35 UTC. The move used `/MOVE /E` without `/XJ` and followed junctions into the Steam installation. At inspection, the game had 28 top-level Data files and no subdirectories. All 24 pinned files still passed the archive manifest check. The Data directory timestamp was 04:36:01 UTC.

The files were found in `D:\StaticAudit\mods\static_audit_s14\Data`. The authorized recovery copied them back using `/E /XJ /COPY:DAT`. All 76 files matched their source by SHA-256 across Shaders (31), Music (28), Video (9), LSData (6) and Textures (2). The restored Data timestamp was **05:51:57 UTC**. Package 13 was 982,476 bytes with SHA-256 `ce66ea74f5d8d6ad94892a8dc5fc860a6e59674d7eca66e4920f2a9639069175`.

The new doctor check verifies the package header and payload length and the presence of Music, Video and LSData. Seven tests cover absent, incomplete and present files. [Section 4](../../../AGENTS.md) requires excluding junctions during tree transfers and prohibits linking individual game Data subfolders into mod mirrors. See the [storage map](../../STORAGE.md).

## Verification

Build 356 ran [s_look_around](../../../scenarios/scripts/s_look_around.txt) headless at 60 Hz with HDR on, Bloom off, AA 0 and shader package 13. V#13839, V#13860, V#13861 and V#13862 had weather sync enabled. **All 11 restored PNGs matched V#13839 byte for byte.** All 33 shots in V#13859–13861 were completely black across x 128–511 and y 96–191 despite successful run statuses.

| Baseline V#13839 | Missing shaders V#13860 | Restored V#13862 |
| --- | --- | --- |
| ![Weye interior](V13839_vib_f01424.png) | ![Only the HUD is visible](V13860_vib_f01424.png) | ![Restored interior](V13862_vib_f01424.png) |

`smoke_restored_1` passed at 05:52:24–05:52:40 on build 323 with the same Weye save, mock driver and shim as `smoke_cleanup_1`. The turn budget changed from 8 to 12. Both activated the door on turn 5 and targeted Aelwin at the first exterior hold. The restored session produced 17 frames and 11 valid exterior samples. [The exterior and autosave are visible](smoke_restored_1_t0010.png).

## Evidence audit

All times below are UTC on 2026-12-22. The review covered 04:35–06:05 and used the actual restoration boundary above. It checked both `vibqa.sqlite` databases, run start and finish times, AI manifests and results, captures and dump timestamps. Neither database recorded an overlapping sweep batch or queued job. The 15 dumps in the affected interval comprise seven static-audit dumps, seven Weye smoke dumps and one for V#13858. Retain them as incident evidence.

| Main QA runs | Start time | Status for comparison |
| --- | --- | --- |
| V#13839, build 356 | 00:30:13 | Valid baseline |
| V#13858, build 323, `s_repro_idle_long` | 05:46:13 | Tainted, failed, dump PID 23832 |
| [V#13859](V13859_vib_f01261.png), build 356 | 05:47:34 | Tainted, weather sync off |
| [V#13860](V13860_vib_f01424.png), [V#13861](V13861_vib_f01424.png), build 356 | 05:48:17, 05:49:27 | Tainted, weather sync on |
| V#13862, build 356 | 05:52:03 | Valid restored control |

| AI sessions | Timing | Assessment |
| --- | --- | --- |
| `sig_c38`, `sig_c42` | Started 03:52:45 and 04:11:26, ended 04:41:04 and 04:37:10 | Started intact, flag the portions after 04:35. [Visible world in c42](../G-190/sig_c42_t1000.png). |
| `sig_c43`, `sig_c44`, `sig_c45` | 04:42:55–04:52:28 | Tainted. [Flat brown world in c44](../G-190/sig_c44_t1000.png). |
| `smoke_cleanup_1` through `_3`, `smoke_cleanup_b135_1` and `_2`, `smoke_b135_oldshim_1` and `_2` | 05:39:53–05:45:22 | Tainted. [Seven Weye crashes and dump IDs](../G-190/README.md). |
| `smoke_gotodoor_1` | 05:45:31–05:45:45 | Tainted, driver gave up |
| `smoke_restored_1` | 05:52:24–05:52:40 | Valid restored control |

### Static audit Wave 7

All 14 local runs in `D:\StaticAudit\vibqa` used audit build 1 (`81c0ecd`) between 04:40:00 and 05:09:51. **None predates the outage.** The [Wave 7 report](../../static_audit/runs/tier1_wave7/summary_report.md) retains the original observations. The six confirmed crashes are in plugin, save, script and text-buffer code that does not use the missing folders, and three stop on the predicted source line, so they stay open. Clean-install reruns are still pending. The source review remains independent of runtime conditions.

| Finding | Local run IDs | Dump time | Status |
| --- | --- | --- | --- |
| [G-184](../G-184/README.md) | 10 | 05:07:49 | Open, confirmed; clean-install rerun pending |
| [G-185](../G-185/README.md) | 14 | 05:09:01 | Open, confirmed; clean-install rerun pending |
| [G-186](../G-186/README.md) | 11 | 05:07:50 | Open, confirmed; clean-install rerun pending |
| [G-187](../G-187/README.md) | 2 | 05:03:01 | Open, confirmed; clean-install rerun pending |
| [G-188](../G-188/README.md) | 3 | 05:03:03 | Open, confirmed; clean-install rerun pending |
| [G-189](../G-189/README.md) | 5, 8 | 05:07:11 | Open, confirmed; clean-install rerun pending |
| S-128 and [additional rendering crash](../G-190/stack_all.txt) | 4, 9 | 05:06:15, PID 16272 | Tainted. The rendering crash matches G-190. S-128 remains deferred. |
| S-115, S-149, S-120 | 6, 7, 12–13 respectively | — | Tainted, remain deferred |
| Initial run | 1 | — | Tainted |
