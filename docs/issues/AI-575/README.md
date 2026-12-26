# AI-575: She stood before the desk with the quest's book and left again

**AI Play** · fixed in code and tests

After AI-569 she knew that the Manual of Spellcraft is in Jeanne's desk. `rt_shara_10` went there three times, stood right in front of it and left without opening it.
The step that opens it followed only when the desk was under the crosshair, and on arrival nothing was.

Now it follows whenever she has arrived and the desk is within 19 m. The search itself walks up to the desk and looks at it.

Tests: `tests/test_play_onward.py`.
