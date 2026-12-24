# AI-394: a dead session is shown as live when Windows gives its process number to a service

**Harness / AI Sessions page. OPEN.** Found 2026-12-24 on the live dashboard.

- **Seen:** session `20261220_194622_7104` (`kvatch-stone-2`) was killed on 2026-12-20 and is shown as LIVE and "playing" three days
  later. It also counts as one of the 12 game slots.
- **Cause:** its process number now belongs to a `svchost.exe`. `owner_alive` (`src/vibqa/play/store.py`) compares the creation time, but
  the dashboard runs without elevation and cannot read it for a system process. `probe_process` then answers "alive, time unknown", and
  the unknown time counts as a match. The same check from an elevated shell reads the time and is right.
- **Idea for a fix:** when the time was recorded but cannot be read now, compare the owner of the process or treat a session as ended
  once its status has not changed for hours.
