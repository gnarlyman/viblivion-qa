# AI-523: A game that `rt-play` could not reach was reported as a game crash

**AI Play / rt-play launch** · fixed, checked in the game

`rt_20261225_162142_542572` ended with "Process crashed with exit code 0x00000001". The game had run normally for 10,000 frames.

- The WebUI starts `rt-play` with the DLL of `[play] web_shim`. That one was built on 2026-12-24 at 11:32, before the realtime stream
  existed, so there was nothing to connect to.
- After 25 seconds the harness gave up and killed the game. It then took the exit code of its own kill for a crash and packaged a critical
  game incident.

Fixed:

- The WebUI takes the play DLL only if it has the realtime stream, else the harness's own build. With neither it refuses to start, and so
  does `vibqa rt-play start`.
- A game that the harness killed itself is no crash. A run that never connected ends as `harness_error` ("Did not run"), not as a clean soak.

Checked with the same build (359), save and models: `rt_20261225_162700_dfdb06`, 211 decisions in 3 minutes, exit code 0.
Tests: `tests/test_rt_play.py`.
