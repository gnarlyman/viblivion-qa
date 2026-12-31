**Harness / QA Issue.** Not a game fault: both games were healthy and parked. Seen 2026-12-31.

## What happened
- 09:53 MST: the stream was switched from `batch1_knight` to `vanilla_new_knight` (`live_video/twitch_settings.json`).
- 10:05:56: `vanilla_new_knight_027` ended the running game (PID 19716, build 408, running since 2026-12-30 16:37, 16 saves loaded, 2,843 MB) and started a new one (PID 20636), again on build 408.
- 10:07:48: `batch1_knight_196`, started by a handover, did the same to PID 23136 (build 410, since 08:27) and started PID 9400.

## Cause
The streamed career is started with a window of 1440x1080, every other one with 640x480 (`career._twitch_launch_args`, #292). `running.differs` held "another window size" for a reason not to go on in a running game, and such a game is told to quit. So each switch of the stream costs two games at their next change of session.

## Fix
The window is no reason any more (`play/running.py`). A session reads the size that the game really draws right after it has taken over. A career that comes on the stream in a running game shows its small window there until its game is started anew.

## Open
- The reason is only in the manifest once the session has ended. The watch on the careers told of a new PID and nothing else.
- `differs` also compares `VIBQA_PDB_RVAS`: a merge that adds a symbol to the shim's list would end every running game the same way.
- A career whose game is ended like that goes on with the build it had (408), not with `on_game_stop_build_id`.
