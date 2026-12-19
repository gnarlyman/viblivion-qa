# G-122 - Baurus obscures the Emperor on entry to the Sanctum

**Investigating a possible game issue in AI and cell transitions.** Reproduced in paired captures on build 135 (`5a9f1a0`) and build 151 (main `30628bd`) on 15 December 2026. These captures establish a visible difference. Its cause and impact on progression are open.

The [door interaction](../../../scenarios/scripts/s_probe_cell_000226a2_00022282.txt) succeeds in both engines. After the load, Viblivion shows the back of Baurus's helmet directly in front of the player. In Retail the Emperor and guards are visible farther down the corridor. The first post-load shot even names different people under the crosshair. Activating the same spot again could therefore select a different actor.

| Capture | Retail R#9438 | Viblivion V#9439 |
| --- | --- | --- |
| Before Activate, 855 | ![Door to The Sanctum](retail-before.png) | ![Same door prompt](port-before.png) |
| After entry, 1110 | ![Emperor Uriel Septim is targeted](retail-1110.png) | ![Baurus is targeted](port-1110.png) |
| Later, 1200 | ![The Emperor and Baurus ahead](retail-1200.png) | ![Baurus still fills the view](port-1200.png) |
| Without Activate, 1200 | ![Trial R2 remains at the door](retail-control.png) | ![Trial V10 remains at the door](port-control.png) |

## Standalone reproduction to try in Oblivion64.exe

1. Load the [Imperial Subterrane checkpoint](../../../scenarios/fixtures/8bf571ab500b1c54092733bbf74029de84e870a1564cdb6fd81ef6eb8e9b7b49.ess) in the Load menu. Keep the view fixed on the door to The Sanctum.
2. After about 2.6 seconds of gameplay, press Activate once. Leave the controls alone through the load.
3. Look straight ahead for the next three seconds. Baurus's back fills the center of the view and obscures the Emperor.

The manual timing has yet to be verified outside automated captures.

## Evidence and limits

[Evidence extracted from the runs](evidence.json) includes the build mapping, fixture and script hashes, and per-engine results rechecked from input and state logs. The private run IDs below belong to investigation `e1cae43dcbe14a28b5b5047df6f057fb`. Both builds used the same four Retail captures without fallback. The last row uses the ordinary shared database.

| Registry and build | Activate pairs | Omission pairs |
| --- | --- | --- |
| Trial 135 | R1 / V6 and R4 / V5 | R2 / V7 and R3 / V8 |
| Trial 151 | R1 / V11 and R4 / V9 | R2 / V10 and R3 / V12 |
| Shared 151 | R#9436 / V#9437 and R#9438 / V#9439 | Controls retained in trial |

- All six activation pairs reached `00022282` and scored `PARTIAL_MATCH` with 79.64% visual and 89.03% state similarity. All four omission pairs stayed in `00022288` with 99.39% visual and 100% state similarity. All had three expected shots. HDR was on, Bloom off, multisampling zero. The port ran headless at 60 Hz.
- Both sides loaded the same save, aimed at the same labeled door, and measured a starting position within 0.42 game units of the source. The only world input was Activate. Retail logged down at 900 and up at 1003 during the load. The shim logged down at relative 158 and up at 161. The script scheduled a three-frame press. Loading changes when the engine polls input.
- The first stretch of continuous destination gameplay began at Retail frame 1014 and shim world frame 178. These clocks differ. The initial player spawn agreed. In R1 / V11, 94 frames into that stretch, the player positions were approximately `(2812.3, 7463.9, -1186.5)` and `(2811.2, 7461.7, -1186.5)`. These are player coordinates. The captures do not contain a synchronized track of Baurus's position or AI state.
- Next, compare actor positions and facing at equal simulation time after loading, then vary the pre-door delay on both engines. Check whether the same input reaches a different interaction. Load timing, save restoration and ordinary scene variation remain possible explanations. No upstream defect has been established.

## Follow-up using saves inside the Sanctum

The [tutorial investigation](../../reports/tutorial_interactions/README.md#additional-interactions) reached the intended speaker on both engines from separate saves facing Baurus and the Emperor. The background behind the Emperor still differs in both repeats on both builds. Each dialogue test starts inside the cell, so neither tells us who a second activation immediately after the original door load would select.
