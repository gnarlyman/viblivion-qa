# H-145: `s_console_world_cmds` Cloud Layer Differs on the 24-bit Retail Golden

| Field | Value |
|---|---|
| **ID** | `H-145` |
| **Domain** | Harness / QA Runner & Scripts (scenario weather sensitivity) — not a viblivion cloud bug |
| **Category / Title** | `s_console_world_cmds` Cloud Layer Differs on the 24-bit Retail Golden |
| **Status** | **OPEN — reclassified: scenario weather roll (inferred)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Found in H-141 validation: with the D3D9-accurate 24-bit stand-in, the Retail cloud layer in `s_console_world_cmds` f1603–f4298 differs from the old 53-bit golden and from viblivion, which matches the 53-bit one (about −4 pp on 7 shots). Suspected: double-precision cloud/sky code that now rounds at 24 bits on Retail but runs SSE2 doubles on x64. If so, this is a real Retail-vs-viblivion difference (Non-Issue precision boundary or a game issue), not a harness one. Untraced. Evidence: `scratchpad\h141\sh_cwc.png`. **2026-12-08 static trace:** `Clouds::Update` (Retail `0x53B730`) matches `TESShared/Sky/Clouds.cpp:45-146`; the scroll accumulator `g_afCloudScroll` (`0xB4315C`) is a float rounded every step (`0x53B96D`–`0x53B98B`); the double speed constant (`0xA3F398`) is exactly float 1/255 like `TESWeather.h:211`. SSE2 equals 24-bit x87 there (verified by disassembly), so no viblivion change follows. Measured: the 24-bit goldens R5379 and R5488 are identical (sky diff 0.00); old R3951 ≈ V5455/V5499 (0.61 vs 0.56 baseline); new vs old 3.6, new vs viblivion 4.0. The offset is already in place before f1603 (world paused while the console is open). End-save GameHour and the mode/cell timeline are bit-identical old vs new. Inferred mechanism: `coc WeyeExterior` changes climate and rolls a weather from CRT `rand()` (`Sky.cpp:1510`, `TESWeatherList.cpp:143`); at 24 bits a float-dependent branch earlier probably changes the `rand()` count, so a different weather scrolls the clouds for 113 gameplay frames (1038–1151) before `fw 00038EF0 1` switches instantly (`Sky.cpp:817-843`) and keeps the scroll. Next: an f1100 shot on both stand-ins. Proposed script fix: open the console right after the load (1150/1154 → 1040/1044, `fw` text 1178 → 1068, Enter 1216/1219 → 1106/1109, keep the 1231 close), cutting the frames under the rolled weather to about 3. Evidence: `scratchpad\h145\sky1603.png`.
