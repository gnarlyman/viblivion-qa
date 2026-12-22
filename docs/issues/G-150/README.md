# G-150 — Wading depth differs between 60 and 240 FPS

- Game candidate / Physics / Wading
- **Open** despite [#115](https://github.com/new-coke/viblivion/pull/115) (`6bbe86f`).
- [`s_g142_rain_ripples_fps`](../../../scenarios/scripts/s_g142_rain_ripples_fps.txt) · builds 277/278 · [G-142 evidence](../G-142/evidence/EVIDENCE.md)

Separate rain and wading timers remove the ripple interaction. Actor depth at 240 vs 60 FPS (−5.0 vs −11.2) still needs a matched starting height.

At Talos Bridge, reference `ff000801` fell from Z 116 at 240 FPS and Z 22 at 60 FPS. At X 322, Y 72897 the water height was zero. The shallower rest kept the wading entry alive and accelerated the old shared timer. Identify the base form, match both spawn heights and compare against Retail.

Local diagnostics from V#12150 onward are in `E:\ViblivionQA\scratch\g142v2\actor_240.txt` and `actor_60.txt`.
