# AI-558: A wait of five seconds took twelve

**AI Play / `rt-play`** · fixed in code and tests

When the journal names the place she is in, she waits five seconds in case somebody comes. A wait that long listens to the scene, and that ended only after twelve
seconds without a word. In `rt_shara_08` the four waits and some planned ones took over two minutes.

In `rt-play`, where the game runs on anyway, such a wait now ends after its five seconds when nobody speaks. Once somebody does, she hears them out as before.

Tests: `tests/test_play_vision.py`.
