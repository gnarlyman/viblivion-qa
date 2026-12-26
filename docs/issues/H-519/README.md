# H-519: The logo movies and the opening film were watched in full

**Type:** Harness / Input proxy. **Status:** fixed, seen in `start_02_001` and `start_03_001`. Found on 2026-12-26: "have it skip the startup movies by clicking".

**Seen:** A new character sat through four logo movies (55 seconds) and the opening film after "New" (116 seconds).

**Cause:** The proxy already had a skip, and it was dead. It counted the frames of the main loop to time its key press. Since the main thread got its own clock (H-280), that count stands still while a movie plays.

**Fix, for every session and mode:** The proxy counts shown frames instead. While a movie plays it presses Activate for one poll every 10 frames. It does so for the logos before the first menu, and for the film after "New". `shim.log` says `startup skip requested` and `opening skip requested`.

| From "New" to the name page | Seconds |
| --- | --- |
| Before (`start_01_001`) | 117 |
| After (`start_03_001`) | 8 |

**Who the character is:** The model used to have the length of the film to answer. The game now waits for it once, at the first menu.

**File:** `tools/vib_shim/vib_sdl2_shim.cpp`. Built to `E:\ViblivionQA\shims\play_movies`. The default proxy is not replaced yet.
