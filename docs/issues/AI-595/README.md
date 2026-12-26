# AI-595: A death ended the session, and she remembered nothing of it

**AI Play** · fixed · seen in `rt_life_09` and every `rt-play` session before it

Mazgra died in the Dagon Shrine and the session was over. The next one would have started from any save, without knowing where she died, or to whom. `rt-play` looked for such memories in the folder of a `play career` character, and characters started with `rt-play` have none. What she learned in fights was lost after each session as well.

**Fix**

- Each character has a life of her own in `_lives/<name>`: `rt_life_09` is the ninth session of `rt_life`. It keeps what she knows of her enemies and where she died.
- After a death she goes on by herself from an earlier save, up to three times within the time limit (`rt-play start --recoveries`). The new session gets the next number.
- Which save: by the rules of `play career` (each one once, then one from outside the place). Two more for `rt-play`: no save from the last minute before the death, and when somebody had taken her gear, one from when she still had it.
- She is told what happened: "You gave Harrow all your things and died without them. Keep your gear on this time: say no when you are asked for it."

Tests: `tests/test_rt_play_life.py` (`test_after_a_death_she_goes_on_from_when_she_still_had_her_gear` and the ones after it).
