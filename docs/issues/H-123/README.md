# ~~H-123: `s_console_world_cmds` Compares a Random Weather Roll Before Its First `fw` Pin~~

| Field | Value |
|---|---|
| **ID** | `H-123` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_console_world_cmds` Compares a Random Weather Roll Before Its First `fw` Pin |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Entering WeyeExterior (script frame 192) picks a random weather, and the scenario doesn't pin it until f3362. Shots f1603–f4298 therefore depend on how many CRT `rand()` draws came before. Any build that changes the draw count (e.g. the G-73 grass fix, build #56) flips the weather: 0x38EF0 clear → 0x38EEF overcast and fog, which takes those shots from about 98.6 to about 42. **Fix:** the script types `fw 00038EF0 1` at frames 1150–1235, before the f1603 arrival shot. It pins 38EF0, the sky Retail rolled in R#3144. The scenario is on the weather-sync opt-out list, so nothing is injected and no frames shift. The logs confirm the pin on both builds. New Retail golden R#3951. b53: 96.59 / 97.73 (V#3960/V#3961). b56 (G-73 fix): 98.50 / 98.50 (V#3962/V#3967; was 86.5). On f1603–f4298 every run now has Retail's sky: b53 about 98.6, b56 about 97.2. b56 matches Retail's crest grass, but its clouds differ a little, probably because its sky was 38EEF for about 180 frames before the pin (not verified). b53's run-to-run spread comes from f4406–f6118: lightning at f4774 (72 vs 99) and a whole-image brightness shift at f5266–f6118 (82–88), not investigated; b56's two runs are byte-identical there. Untested follow-up: put `fw` before the `coc` so the roll on entry never happens.
