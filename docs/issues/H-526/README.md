# WebUI :8770 listener closes on WinError 64 + immutable frame URL collision

**Classification:** Harness / QA Issue (WebUI Live Video & Static Cache)

## Symptoms
1. All 6 active tiles on `#ai?all=1` dropped out of `Live` H.264 video and degraded to slow periodic static updates (`09:23:48 MST`).
2. Non-Live fallback tiles (`vanilla_new_good_001` and `vanilla_new_knight_001`, slots 5-6 past `MOST_VIDEOS = 4`) flickered between Main Menu and in-game frames up to `t0101`.

## Evidence & Root Causes
1. **Listener death (`WinError 64`):** `E:\ViblivionQA\logs\web-local.log` `L213230-213245` recorded `OSError: [WinError 64] The specified network name is no longer available` during `IocpProactor.accept` (`AcceptEx`). CPython 3.13's `ProactorEventLoop._start_serving` (`Lib\asyncio\proactor_events.py:887-894`) catches any `OSError` and closes the listening socket `('0.0.0.0', 8770)` while keeping `pythonw.exe` (`PID 11928`) alive. `netstat -ano` showed zero listening sockets on `:8770`. All WebSocket `/api/ai/sessions/<sid>/video` handshakes failed, streamers exited after `LINGER_S = 20s` (`viewers: 0`), and all fallback image/poll traffic serialized over one existing keep-alive socket (`192.168.0.200:56972`) with `askAgain` (`&again=1..3`) until `GET /api/ai/vitals?sid=batch1_good_174` (`L214410`) consumed it.
2. **Immutable frame URL collision:** `src/vibqa/web/ai.py` serves frames with `Cache-Control: private, max-age=86400, immutable` without a session-birth version query param. When aborted `09:09 AM` `vanilla_new_{good,knight}_001` runs were deleted and recreated at `09:17 AM`, Chrome served cached Main Menu JPEGs for `t0000..t0101` alongside uncached live frames.

## Fix Plan
- Add `keep_listening(loop)` in `src/vibqa/net.py` to retry transient `AcceptEx` errors (`WinError 64/121/995/1236/10053/10054/10057`, `ECONNABORTED/ECONNRESET/ENOTCONN/ETIMEDOUT`), close leaked accept sockets, and retrieve internal `accept_coro` task exceptions. Wire it in `web/app.py` and `live/streamer.py`.
- Add `?v=<pid_started_hex>` session-birth version to `_frame_url` in `src/vibqa/web/ai.py`, preserve existing query strings in `ai_shared.js:thumb()`, and strip only `w=` in `ai_watch.js`.
