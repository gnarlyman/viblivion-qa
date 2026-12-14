# H-188 Motion Lab playback obscured camera judder

**Harness / QA Runner & Scripts. Fixed locally in the generated player.**

A 120 FPS capture played at 10 FPS by default. The fastest option was 20 FPS. On V#769 and V#668, the third-person VSync walk and turn comparison, Chromium measured 9.79 updates per second with a median interval of 100 ms.

Both sides now decode before playback. The player draws paired frames and updates the cursor in one browser refresh callback. Every frame mode advances by at most one source frame per callback. This keeps alternating motion visible even on a slower monitor. Timed modes can skip frames. The viewer reports the drawing rate, number of skipped source frames and longest interval.

The same V#769 and V#668 comparison in Chromium reached 60.0 updates per second, a 16.7 ms median and 16.8 ms maximum after buffering. All 209 sampled frame pairs were consecutive across a loop and the image labels matched. The [browser tests](../../../tools/motion_lab/test_playback.py) hold one side of a pair back and cover pause, seeking, selection changes and loop boundaries.

[Before](before-npc.png) and [after](control-769.png) show the controls for the same comparison. Timing logs are under the scratch lab's `motion/web` directory. The measurements cover browser drawing only. Monitor scanout, input delay and engine smoothness remain separate questions.
