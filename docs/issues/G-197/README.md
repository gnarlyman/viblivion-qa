# G-197: `NiSemaphore` / `BSTaskThread::SignalSemaphore()` Permanent Worker Deadlock & `Test()` Count Leak

| Field | Value |
| --- | --- |
| **ID** | `G-197` (found while investigating [`G-196`](../G-196/README.md)) |
| **Found by** | **AI Play investigation** — uncovered while triaging the live wait freeze in [`G-196`](../G-196/README.md) (`nat_01_zzy`, Build 357), not from a static analysis sweep |
| **Domain** | Game Issue (`viblivion`, original Oblivion bug) / Concurrency & Background Task Loading |
| **Severity** | `CRITICAL` |
| **PR Relation** | `FIX_PR_OPEN` — [`gnarlyman/viblivion#67`](https://github.com/gnarlyman/viblivion/pull/67) |
| **Status** | **FIX PR OPEN ([`gnarlyman/viblivion#67`](https://github.com/gnarlyman/viblivion/pull/67)) — Deterministically confirmed via Win32 C++ harness (`2000/2000` deadlocks and `10001` count leak before vs `0/2000` and `1` after); in-game `@repro` smoke test passed on fix build** |
| **Root Cause** | `src/Gamebryo2.0/CORELIBS/NiSystem/Win32/NiSemaphore.inl:40-62`, `src/TESShared/BSTaskManager.inl:41-45` |

## Summary & Root Cause

Original Oblivion concurrency bug (Retail `1.2.0416` uses the same inlined logic):

1. **Permanent worker deadlock:**
   - `BSTaskThread` (`src/TESShared/BSTaskManager.cpp:25-26`) constructs `Semaphore(0)` and `PauseSemaphore(1)`, both with `m_iMaxCount = 1`.
   - `BSTaskThread::SignalSemaphore()` (`src/TESShared/BSTaskManager.inl:41-45`) gates signaling on a non-atomic check: `if (!Semaphore.GetCount()) Semaphore.Signal();`.
   - `NiSemaphore::Signal()` (`src/Gamebryo2.0/CORELIBS/NiSystem/Win32/NiSemaphore.inl:40-46`) unconditionally calls `NiAtomicIncrement((int&)m_iCount)` and ignores `ReleaseSemaphore()` failure (`ERROR_TOO_MANY_POSTS` = `298` on Windows; `s->iCount + lReleaseCount > s->iMax` returns `FALSE` in `src/Port/Posix/Win32Posix.cpp:745-746`).
   - When two callers concurrently observe `GetCount() == 0`, `m_iCount` drifts to `2` while the kernel semaphore caps at `1`. After one wake (`kernel: 1 -> 0`, `m_iCount: 2 -> 1`), the worker blocks forever in `WaitSemaphore()`, and every subsequent `SignalSemaphore()` sees `GetCount() == 1 != 0` and skips waking it permanently. `IOManager::LoadQueuedPriority()` (`src/TESShared/IOManager.cpp:1088`), including post-wait loading (`src/Oblivion/Misc/Main.cpp:3051`), then waits forever.
2. **`NiSemaphore::Test()` count leak & wait status check:**
   - `NiSemaphore::Test()` (`NiSemaphore.inl:59-62`) never called `NiAtomicDecrement((int&)m_iCount)` when acquiring the semaphore, leaking `PauseSemaphore.m_iCount` upward on every `BSTaskManagerThread::ThreadUpdate()` loop (`src/TESShared/IOManager.cpp:76, 110`).
   - Both `Wait()` and `Test()` checked `!= WAIT_TIMEOUT` instead of `== WAIT_OBJECT_0`, which would falsely decrement `m_iCount` on `WAIT_FAILED`/`WAIT_ABANDONED`.

Both deadlock fixes are required: rolling back `m_iCount` on `!ReleaseSemaphore()` stops permanent drift, and removing the `!Semaphore.GetCount()` guard closes the check-then-act race and transient lost-wakeup window.

## How This Happens Naturally in Gameplay

Any normal play that overlaps background streaming with saves, waits, or loading screens can hit the race:
- `IOManager::AddTask()` (`src/TESShared/IOManager.cpp:125`) and `ModelLoader::AddBackgroundCloneReference()` (`src/TESShared/ModelLoader.cpp:2773`) signal worker threads concurrently with main-thread `Pause()`/`Resume()` (`src/TESShared/IOManager.cpp:923`).
- `TESSaveLoadGame::SaveGame()` performs 4 rapid `Pause()`/`Resume()` transitions in a single save (`src/TESShared/TESSaveLoadGame.cpp:923, 6891, 6893, 1127`), and `LoadingMenu::ChaseBarUpdate()` pauses/resumes during redraws.
- Immediately after a Wait autosave, `Main.cpp:3051` invokes `pIOManager->LoadQueuedPriority(IO_TASK_PRIORITY_VERY_LOW)`, which hangs forever if a worker missed its wakeup.

## Evidence & Verification

- **Deterministic Win32 C++ harness (`nisemaphore_deadlock_repro.cpp`, VS2022 BuildTools x64):**
  ```text
  [Test 1 - SignalSemaphore deadlock] fixed=0 trials=2000 deadlocks=2000 too_many_posts=2000 timeout_m_iCount=1 last_m_iCount=1
  [Test 1 - SignalSemaphore deadlock] fixed=1 trials=2000 deadlocks=0 too_many_posts=2000 timeout_m_iCount=0 last_m_iCount=0
  [Test 2 - PauseSemaphore Test() leak] fixed=0 iterations=10000 final_m_iCount=10001 (expected 1)
  [Test 2 - PauseSemaphore Test() leak] fixed=1 iterations=10000 final_m_iCount=1 (expected 1)
  ```
- **Build & link (`fix/g197-nisemaphore-bstask-deadlock` @ `01bcc425`):** `python -I toolchain/build_x64.py --link` -> `compiled 1617 in 75s`, all 21 projects `fail 0`, `link exit 0; 0 unresolved-symbol errors`.
- **In-game `@repro` smoke test (newly built `Oblivion64.exe`, 4 `autosave.ess` writes, 4 exterior cells, 2 `pcb` calls, recovery restore, `qqq`):** `EXIT=0` (`54.5s`), `Repro.log`:
  ```text
  $x_ic = 32309.2949  (player.GetPos X)
  PASS  player.GetPos X = -71680.0000  (expected != 32309.3)
  G-197 exterior streaming and autosave stress: PASS (1 passed, 0 failed, 0 errors)
  ```
- **Lint & merge check:** `python -I toolchain/tools/lint.py --base fork/main` -> `lint: 0 problem(s) in 2 changed file(s)`; `git merge-tree --write-tree origin/main HEAD` -> exit `0` (`da36c0de7827013451e3ae8e4a0f50b0fafc3838`).
- **Honesty note:** The in-game check-then-act race window is microsecond-wide and timing-sensitive, so the `@repro` script verifies stability under stress rather than hitting the race deterministically; deterministic before/after proof comes from the C++ Win32 harness. [`G-196`](../G-196/README.md) has not yet been caught with a `freeze.dmp`, so `G-197` is its primary suspect rather than proven to be its sole cause.

## Standalone Reproduction (`Oblivion64.exe` only)

> **Note:** Hitting the few-nanosecond check-then-act window in live play is **very rare** (only potentially seen once across 2,492 AI sessions in [`G-196`](../G-196/README.md)). As a result, **`g197_stream_autosave.txt` is expected to pass on unpatched builds in most runs** — treat it as a non-deterministic in-game stress/smoke script rather than a fail-before / pass-after reproducer. Deterministic before/after reproduction is provided by `nisemaphore_deadlock_repro.cpp` below.

<details>
<summary>In-game stress/smoke script (rare race — expected to pass on unpatched builds in most runs): <code>g197_stream_autosave.txt</code> (expand, click Copy, then press <code>Ctrl+V</code> in console or run <code>repro &lt;path&gt;</code>)</summary>

```text
@repro G-197 exterior streaming and autosave stress
; Cycles exterior cell loads, autosaves, and PurgeCellBuffers to exercise
; BSTaskThread / NiSemaphore wakeups and Pause/Resume transitions concurrently.
; Timing-sensitive in live play (deterministic proof is in the C++ harness);
; confirms no worker deadlock or hang across repeated cell/autosave transitions.
@fps 60
coc ICMarketDistrict01
@wait load
@wait 1s
@let x_ic = player.GetPos X
autosave
@wait 1s
coc WeyeExterior
@wait load
@wait 1s
autosave
@wait 1s
pcb
coc AnvilExterior01
@wait load
@wait 1s
autosave
@wait 1s
coc ChorrolExterior01
@wait load
@wait 1s
autosave
@wait 1s
pcb
@expect player.GetPos X != $x_ic
```

</details>

<details>
<summary>Deterministic C++ harness: <code>nisemaphore_deadlock_repro.cpp</code> (expand, click Copy)</summary>

```cpp
// Standalone Win32 reproducer for G-197:
// 1. BSTaskThread::SignalSemaphore() + NiSemaphore::Signal() permanent deadlock
//    when two callers concurrently observe GetCount() == 0 on a max-count-1
//    semaphore (m_iCount drifts to 2 while kernel count caps at 1; after one
//    wake m_iCount stays at 1 and all future SignalSemaphore() calls skip).
// 2. NiSemaphore::Test() count leak on PauseSemaphore(1) (never decrements
//    m_iCount on WAIT_OBJECT_0).
//
// Build (VS2022 x64 Developer Command Prompt):
//   cl /nologo /O2 /EHsc /std:c++17 nisemaphore_deadlock_repro.cpp /Fe:nisemaphore_deadlock_repro.exe
// Run:
//   nisemaphore_deadlock_repro.exe

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <atomic>
#include <cstdio>
#include <thread>

struct NiSemaphoreSim {
    HANDLE m_hSemaphore;
    LONG m_iCount;
    LONG m_iMaxCount;
    bool m_bFixed;
    std::atomic<LONG> m_lTooManyPosts{0};

    explicit NiSemaphoreSim(LONG aiCount, bool abFixed)
        : m_iCount(aiCount), m_iMaxCount(1), m_bFixed(abFixed) {
        m_hSemaphore = CreateSemaphoreA(nullptr, m_iCount, m_iMaxCount, nullptr);
    }

    ~NiSemaphoreSim() {
        CloseHandle(m_hSemaphore);
    }

    LONG GetCount() const {
        return m_iCount;
    }

    LONG Signal() {
        LONG iCount = InterlockedIncrement(&m_iCount);
        if (!ReleaseSemaphore(m_hSemaphore, 1, nullptr)) {
            if (GetLastError() == ERROR_TOO_MANY_POSTS)
                m_lTooManyPosts.fetch_add(1, std::memory_order_relaxed);
            if (m_bFixed)
                iCount = InterlockedDecrement(&m_iCount);
        }
        return m_bFixed ? iCount : m_iCount;
    }

    DWORD Wait(DWORD aiTime) {
        DWORD ires = WaitForSingleObject(m_hSemaphore, aiTime);
        bool bAcquired = m_bFixed ? (ires == WAIT_OBJECT_0) : (ires != WAIT_TIMEOUT);
        if (bAcquired)
            InterlockedDecrement(&m_iCount);
        return ires;
    }

    bool Test() {
        DWORD ires = WaitForSingleObject(m_hSemaphore, 0);
        if (m_bFixed) {
            if (ires == WAIT_OBJECT_0) {
                InterlockedDecrement(&m_iCount);
                return true;
            }
            return false;
        }
        return ires != WAIT_TIMEOUT;
    }
};

static void RunDeadlockTest(bool abFixed, int iTrials) {
    int iDeadlocks = 0;
    LONG lFinalCountOnTimeout = 0;
    LONG lTotalTooManyPosts = 0;
    LONG lLastCount = 0;

    for (int t = 0; t < iTrials; ++t) {
        NiSemaphoreSim sem(0, abFixed);
        // Barrier placed at the check-then-act boundary (after GetCount() == 0,
        // before Signal()) to deterministically hit the legal concurrent
        // interleaving between two callers (e.g. IOManager::AddTask /
        // AddBackgroundCloneReference racing with Pause()/Resume()).
        std::atomic<int> passedCheck{0};

        auto producer = [&]() {
            if (!abFixed) {
                if (!sem.GetCount()) {
                    passedCheck.fetch_add(1, std::memory_order_release);
                    while (passedCheck.load(std::memory_order_acquire) < 2) {
                        YieldProcessor();
                    }
                    sem.Signal();
                }
            } else {
                passedCheck.fetch_add(1, std::memory_order_release);
                while (passedCheck.load(std::memory_order_acquire) < 2) {
                    YieldProcessor();
                }
                sem.Signal();
            }
        };

        std::thread p1(producer);
        std::thread p2(producer);
        p1.join();
        p2.join();

        // Worker wakes once (consumes the single kernel token).
        sem.Wait(50);

        // Next caller tries to wake the worker again.
        if (!abFixed) {
            if (!sem.GetCount())
                sem.Signal();
        } else {
            sem.Signal();
        }

        // Worker attempts to consume the new wakeup.
        DWORD rc = sem.Wait(20);
        if (rc == WAIT_TIMEOUT) {
            ++iDeadlocks;
            lFinalCountOnTimeout = sem.GetCount();
        }
        lLastCount = sem.GetCount();
        lTotalTooManyPosts += sem.m_lTooManyPosts.load();
    }

    std::printf(
        "[Test 1 - SignalSemaphore deadlock] fixed=%d trials=%d deadlocks=%d "
        "too_many_posts=%ld timeout_m_iCount=%ld last_m_iCount=%ld\n",
        abFixed ? 1 : 0, iTrials, iDeadlocks, lTotalTooManyPosts,
        lFinalCountOnTimeout, lLastCount);
}

static void RunTestLeakCheck(bool abFixed, int iIterations) {
    NiSemaphoreSim pauseSem(1, abFixed);
    for (int i = 0; i < iIterations; ++i) {
        if (!pauseSem.Test())
            pauseSem.Wait(INFINITE);
        pauseSem.Signal();
    }
    std::printf(
        "[Test 2 - PauseSemaphore Test() leak] fixed=%d iterations=%d final_m_iCount=%ld (expected %d)\n",
        abFixed ? 1 : 0, iIterations, pauseSem.GetCount(), 1);
}

int main() {
    RunDeadlockTest(false, 2000);
    RunDeadlockTest(true, 2000);
    RunTestLeakCheck(false, 10000);
    RunTestLeakCheck(true, 10000);
    return 0;
}
```

</details>

## Fix ([`gnarlyman/viblivion#67`](https://github.com/gnarlyman/viblivion/pull/67))

- `src/Gamebryo2.0/CORELIBS/NiSystem/Win32/NiSemaphore.inl` (`#ifdef VIBLIVION`): `Signal()` rolls back `m_iCount` when `ReleaseSemaphore()` returns `FALSE` and returns the adjusted count; `Wait()` and `Test()` check `== WAIT_OBJECT_0`, and `Test()` decrements `m_iCount` on acquisition.
- `src/TESShared/BSTaskManager.inl` (`#ifdef VIBLIVION`): `BSTaskThread::SignalSemaphore()` calls `Semaphore.Signal()` unconditionally without the non-atomic `!Semaphore.GetCount()` check.
- Retail `#else` branches remain unchanged.

## Related

- [`G-196`](../G-196/README.md) — Wait/autosave freeze on Build 357 (`nat_01_zzy`); `G-197` is the primary suspect.
- [`S-41`](../S-41/README.md) — `IOManager::Pause/Resume` race with `BackgroundCloneThread`.
