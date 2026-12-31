**Harness / QA Issue.** Discovered during `H-527` investigation on 2026-12-31. Not a game bug.

## Problem
`src/vibqa/play/career.py` contains `_upgrade_supervisor()`, which calls `os.execve(sys.executable, cmd, child)` whenever:
```python
(old / "src/vibqa/play/career.py").read_bytes() != (code / "src/vibqa/play/career.py").read_bytes()
```
Empirically verified on this host's Windows `uv` CPython `3.13.16` build (`cpython-3.13.16-windows-x86_64-none`):
- Calling `os.execve(sys.executable, ...)` unconditionally crashes immediately with **`0xC0000005` (`STATUS_ACCESS_VIOLATION`)**.
- Calling `os.execve(sys._base_executable, ...)` also crashes immediately with **`0xC0000005`**.
- Minimal repro: `os.execve(sys.executable, [sys.executable, "-V"], dict(os.environ))` returns `0xC0000005` with empty stdout/stderr.

## Active Exposure
`batch1_knight`'s live career supervisor (`PID 27792`, started `2026-12-31T05:40:33 UTC`, streaming live on Twitch) is running code snapshot `534d61f0be8c`, which has `_upgrade_supervisor()` loaded in memory. Any commit to `main` that changes a single byte of `src/vibqa/play/career.py` will trigger `os.execve(...)` on `PID 27792`'s next session boundary and crash the supervisor with `0xC0000005`.

(`vanilla_new_evil`, `vanilla_new_good`, and `vanilla_new_knight` also have `_upgrade_supervisor()` in recent snapshots.)

## Required Guardrail & Future Fix
- **DO NOT edit `src/vibqa/play/career.py`** while `batch1_knight` supervisor `PID 27792` (and any other supervisor running `_upgrade_supervisor()` via `os.execve`) is live on this host.
- When ready to fix during a supervisor restart window, replace `os.execve` on Windows with spawning a detached replacement supervisor process (`subprocess.Popen`) after releasing `playing.json`, or wait for the current session to exit cleanly.
