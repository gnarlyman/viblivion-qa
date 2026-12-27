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
