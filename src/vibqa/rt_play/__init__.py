"""`rt-play`: play that never stops the game.

- With a character (`lives`, `pilot`, `moves`, `minds`): a `PlaySession` with the senses and skills of
  `situation-v1`. A decision model picks each move from a list in a fraction of a second, and a language model
  plans in the background (AI-526).
- `soak_explore` (`runner` and the rest): 1 to 12 games that wander in search of crashes. It has nothing of
  `vibqa.play`. It talks to `vib_sdl2_shim.dll` through shared memory (`Local\\vibqa_rt_<pid>`), reads the
  picture from `Local\\vibqa_live_<pid>`, and has its own flight recorder and watchdog.
"""

from __future__ import annotations

MODE_ID = "rt-play-v1"
SCHEMA_VERSION = 1

__all__ = ["MODE_ID", "SCHEMA_VERSION"]
