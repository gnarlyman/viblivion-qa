# G-196: the game froze once after pressing Wait (Turn 1583)

**Status: OPEN, candidate. Caught live during AI play; seen once; not reproduced; autosave and S-67 ruled out; freeze occurred inside Turn 1583 wait execution/completion.**

- **Build:** 357 (`main-786d007`), headless shim, AI play session `nat_01_zzy` (not from a static analysis sweep).
- **What happened (2026-12-23):** outdoors near Black Rock Caverns (`cell=0x0000003C`, `(-73335.4, 105542.7, 15283.9)`). An imp died (`0xFF001554`, `life=1`), and the player opened the Wait menu (`1012`) and pressed Wait (1 hour). `autosave.ess` finished writing intact, 31 more frames ran cleanly (`Autosaving...` remained on screen only because `Interface::ShowText` displays for 1.0 s / 60 frames), and then the game stopped producing frames on Turn 1583 (`obs_timeout` after 180 s).
- **Exact forensic timeline (`shim.log`, mailbox mtimes, `t1579.png`):**
  - `08:09:20.422` (`act_001581.txt`, `f=15616`): pressed `T` (`dik=0x14`) 5 frames after Imp `0xFF001554` died; `SleepWaitMenu` (`1012`) opened at `f=15617` (`obs_001582.json` at `.535`).
  - `08:09:20.564` (`act_001582.txt`, `f=15632`, `frames 37`): clicked Wait (1 hour) at `f=15635..15638`.
  - `08:09:20.607` (`f=15638`): `autosave.ess` finished writing intact (`1,312,743/1,312,743` bytes, `eof_delta=0`, `recs=12325`, `created=37`, `formIdsTable=9781`, `temp_fx=2338`).
  - `08:09:20.607 -> .717` (`f=15639..15669`): 31 more frames ran normally; `TURN end seq=1582 f=15669 reason=completed`; `obs_001583.json` written with `hud=['Autosaving...']`.
  - `08:09:20.745` (`act_001583.txt`, `f=15670`, `frames 240`, 0 events): `TURN start seq=1583 f=15670` logged, then silence for 180 s.
  - `08:12:20.750 -> 08:12:51`: `obs_timeout: no obs 1584 after 180 s`; `mailbox/stop` written; main thread never reached `TurnGate()` within `30.19 s`; force-killed (`exit_code=1`, `killed=True`).
- **Ruled out:**
  - **Autosave corruption & [S-67](../S-67/README.md):** `autosave.ess` parses completely (`parse_complete=True`, `eof_delta=0`) and 31 frames ran after it closed. `TESSaveLoadGame::Autosave()` calls `SaveGame(0, "autosave", false)` directly and never calls `GenerateSaveGameFileName`.
  - **`RenderThread` deadlock waited on by Main:** `RT: watchdog started` was logged; `RtWatchdogMain` aborts with `0xDEAD` after 20 s if `g_iRtMainWaitOn != 0`, and did not fire in 180 s.
  - **Shim hang:** `DrainWorkers` (200 ms timeout) and `RtShotSync` (1000 ms timeout) had 0 hits, `TurnHold` returned, and `AudioOpenAL::Callback` is lock-free.
  - **Deterministic wait repro on Build 357:** `5/5` consecutive 1-hour waits from `autosave.ess` passed in `102–103` frames (`16 s`, `exit=0`). A full 1,584-turn replay from `nat_01_zzx_t01650\save.ess` exited `0` (`205.7 s`), though combat drifted ~14 frames after Crumbling Mine so the imp was still alive at turn 1581.
- **Standalone reproduction:** none exists for `G-196` itself yet (awaiting a `freeze.dmp` if it recurs). See [`G-197`](../G-197/README.md) for the inline `@repro` stress script and deterministic C++ Win32 harness covering the primary suspect.
- **Primary suspect:** [`G-197`](../G-197/README.md) — `NiSemaphore` / `BSTaskThread::SignalSemaphore()` permanent worker deadlock and `NiSemaphore::Test()` count leak ([`gnarlyman/viblivion#67`](https://github.com/gnarlyman/viblivion/pull/67)). `SaveGame()` performs 4 rapid `Pause()`/`Resume()` transitions (`TESSaveLoadGame.cpp:923, 6891, 6893, 1127`), exposing the race right before post-wait `IOManager::LoadQueuedPriority()` (`Main.cpp:3051`).
- **Secondary candidates:**
  - [`S-41`](../S-41/README.md) (`IOManager::Pause/Resume` race with `BackgroundCloneThread`).
  - [`S-185`](../S-185/README.md) (`ProcessLists::UpdateHighList` flag-21 `0x200000` `continue` without advancing `pmoblist`, called by `PlayerSleep()`).
  - `ProcessLists::Update3DAfterResting()` (`ProcessLists.cpp:3425-3470`): restarts `plist = pheadlist` after `AddReference(pactor)`; can spin if an actor matches while `AddReference` returns without queuing 3D.
  - Main-thread Vulkan/driver stall (menu frames present on main thread, bypassing `RT watchdog`).
- **How rare:** the only in-play wait/autosave `obs_timeout` across 2,492 AI sessions on disk in `E:\ViblivionQA\ai_sessions` (the other two `obs_timeout` sessions were `NG_flow_02` and `NG_title_07` at boot/title).
- **Next time:** the harness now writes `freeze.dmp` to the session folder before it kills a frozen game (`src/vibqa/runners/freeze_dump.py`). `cdb -z freeze.dmp`, then `~*k`, shows where every thread is.
