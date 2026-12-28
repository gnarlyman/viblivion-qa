# G-209 · Sound library aborts while the game closes

| Field | Value |
| --- | --- |
| **Domain** | Game Issue (`viblivion`) / Shutdown, audio (OpenAL Soft) |
| **Status** | **OPEN.** Seen once. Harmless for the player: the game was already closing. |
| **Crash** | `0x40000015` (abort), `OpenAL32.dll+0x27714b`, build 385, 2026-12-27 05:15, AI session `lion_lab_new3` |
| **Dump** | `F:\ViblivionQA\dumps\Oblivion64.exe.31648.dmp` (rotates away) |

## What is known

- The harness had sent "stop" (12:15:10 UTC), and the game was quitting. No save or progress was lost.
- The stack holds only OpenAL and system code. Texts on it: `std::__condvar::~__condvar()` and `.../bits/std_mutex.h` (GCC 15, mingw), next to the loader's "Process ... exiting".
- So a check in OpenAL's C++ library failed: a condition variable was destroyed while a thread was still registered as waiting on it. That happens when the process exits, Windows ends the other threads, and the DLL then destroys its global objects.

## Likely cause (not proven)

- The sound device was still open when the DLL was unloaded. `AudioCloseForExit` (AudioOpenAL.cpp:764-776) closes it from an `atexit` handler, so an exit that skips `atexit` (or runs it after the DLL's own cleanup) leaves the device open.
- **Next step:** log whether "audio close" was reached when it happens again (`ExitTrace` writes it).

## Reproduction

None yet. Quitting is the only step known, and it was seen once.

## Resolution & Verification (2026-12-27)

- **Classification:** Game Issue (`viblivion`) — Shutdown / Audio (`OpenAL Soft` 1.25.2 device teardown ordering on direct `ExitProcess` and console-control exits).
- **Forensic Proof (`Oblivion64.exe.31648.dmp`):**
  - Thread `tid=13468` entered `kernel32!ExitProcess(0)` -> `ntdll!RtlExitUserProcess` -> `ntdll!LdrShutdownProcess` while `port::s_pContext` (`0x26f2b435770`) and `port::s_pDevice` (`0x26f2b453a50`) were still open (`AudioCloseForExit()` skipped).
  - `RtlExitUserProcess` terminated OpenAL Soft's background worker thread while parked on GCC 15 `libstdc++`'s static 16-slot waiter pool `__waiter_pool_base::_S_for` (`OpenAL32.dll+0x2a6980`, slot `14` at `+0x2a7080`, winpthreads `cond_t->waiters_count_ = 1`).
  - During `LdrShutdownProcess`, MinGW's `__DllMainCRTStartup` executed `_cexit` -> `~__waiter_pool_base` (`+0xb4f10`) -> `std::__condvar::~__condvar()` -> `pthread_cond_destroy` (`+0x1399c0`), returning `EBUSY (16)` and tripping `__glibcxx_assert_fail` (`OpenAL32.dll+0x2770d0` -> `+0x27714b` `msvcrt!abort()` -> `0x40000015` `STATUS_FATAL_APP_EXIT`).
- **Fix (`gnarlyman/viblivion#93` onto `stack/5-render-ui-audio`, commit `14a915ace9f277775d3e739aebd61e63841f71a9`):**
  - Synchronized OpenAL device/context teardown under an immortal process-lifetime `std::mutex` and atomic `s_pContext` across `Device::Release`, `AudioCloseForExit`, `atexit`, and a Win32 `SetConsoleCtrlHandler` callback in `src/Port/SDL/AudioOpenAL.cpp`.
  - Added `ExitTrace` + `port::AudioCloseForExit()` before direct `ExitProcess` calls in `MessageHandler::Error`, `Tile::ReadXML`, and `Main::InitRenderer`, plus `ExitTrace("shutdown start")` on `VIBLIVION_SDL` desktop shutdowns.
- **Verification (Build `#395`, `fix-g209-openal-shutdown` vs Build `#393`, `qa-live-rc1`):**
  - **Standalone 255-plugin `MessageHandler::Error` -> `ExitProcess(0)` repro (`DEBUG_ONLY_THIS_PROCESS` breakpoint at `OpenAL32.dll+0x2770d0`):**
    - Before (Build `#393`): `exit_traces = []`, hit `OpenAL32.dll+0x2770d0` (`bits/std_mutex.h:160`, `std::__condvar::~__condvar()`, `__e != 16` -> `+0x27714b` `0x40000015`).
    - After (Build `#395`): `exit_traces = ['exit: MessageHandler::Error', 'exit: audio close (open)']`, `PortLog = 'OpenAL: device closed (AudioCloseForExit)'`, `0` assertion hits, `exit_code = 0`.
  - **Normal gameplay & shutdown (`s_look_around`, `V#15433`):** `status=ok`, `exit_code=0`, `clean_quit=true`, `11/11` captures, `vibqa pe-audit` `ok=true`, `lint.py` `0` problems.

## Follow-Up Resolution: Remote `ExitProcess` / `FatalExit` Thread Injection (2026-12-28)

- **Build `#398` Surfaced Dumps (`5x` `ai_lab_*`):**
  - `ai_lab_ai842_new` (`9948.dmp`), `ai_lab_ai861_old` (`14356.dmp`), `ai_lab_ai861_dbg3` (`16540.dmp`), `ai_lab_ai861_dbg4` (`31052.dmp`), and `ai_lab_ai861_dbg5` (`344.dmp`) all aborted with `0x40000015` at `OpenAL32.dll+0x27714b`.
  - Unwinding `Oblivion64.exe.344.dmp` (`tid=21800`, 1 remaining thread) showed `ntdll!RtlUserThreadStart -> kernel32!BaseThreadInitThunk -> kernel32!FatalExit+0xb -> ntdll!RtlExitUserProcess -> ntdll!LdrShutdownProcess -> OpenAL32.dll` (`~__waiter_pool_base` / `std::__condvar::~__condvar()`): external termination helpers (`taskkill` without `/F` / MSYS `kill`) inject a remote thread into `SUBSYSTEM:WINDOWS` `Oblivion64.exe`, bypassing both `SetConsoleCtrlHandler` and `atexit`.
- **Fix (`gnarlyman/viblivion#111` onto `stack:threading-render`, commit `5298d89e87b408596567b330049bd047fe1046ff`):**
  - Pre-resolves `NtQueryInformationThread` and process-exit thread start addresses (`kernel32!ExitProcess`, `kernelbase!ExitProcess`, `kernel32!FatalExit`, `ntdll!RtlExitUserProcess`) inside `AudioCreateDevice()` in `src/Port/SDL/AudioOpenAL.cpp`.
  - Registers a `.CRT$XLB` `PIMAGE_TLS_CALLBACK` (`g_pfnAudioTlsCallback`) that inspects `ThreadQuerySetWin32StartAddress` on `DLL_THREAD_ATTACH` and queues `AudioExitApc` via `QueueUserAPC(AudioExitApc, GetCurrentThread(), 0)` so `AudioCloseForExit()` runs via `NtTestAlert` immediately after `LdrpLoaderLock` is released and before `BaseThreadInitThunk` invokes `ExitProcess`/`FatalExit`.
- **Verification (`Build #399`, `qa-live-rc5` @ `0ca66d0f209dc86ac3cacb4222073ee26e7a0760`):**
  - `E:\ViblivionQA\repro\test_g209_remote_exit.py`: Build `#398` produced WER crash dumps on both remote `ExitProcess` (`pid=24936`) and remote `FatalExit` (`pid=23636`); Build `#399` (`qa-live-rc5`) logged `exit: remote ExitProcess APC` + `exit: audio close (open)` with `rc=0` and **`0` WER dumps** on both remote `ExitProcess` (`pid=24764`) and remote `FatalExit` (`pid=33532`).
  - Regression smoke on Build `#399`: `V#15444` (`s_look_around --shim`) and `V#15445` (`s_npc_brawl --shim --guard-heap 1`) both passed (`status=ok`, `exit_code=0`, `clean_quit=true`); `vibqa pe-audit` `ok=true`.
