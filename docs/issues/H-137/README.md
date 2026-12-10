# H-137: Cloud Scroll Offset Keeps a Random Pre-Pin Weather's Effect After `fw`

| Field | Value |
|---|---|
| **ID** | `H-137` |
| **Domain** | Harness / QA Runner (weather) |
| **Category / Title** | Cloud Scroll Offset Keeps a Random Pre-Pin Weather's Effect After `fw` |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`Clouds::Update` adds wind × cloud speed to `g_afCloudScroll` every frame, and nothing resets it, including `ForceWeather`. Speeds from Oblivion.esm (wind / lower / upper): Thunderstorm 81/101/63, Rain 14/71/25. So a random weather rolled at a load (H-130 / G-74 random-stream class) leaves the cloud layer permanently displaced after the harness pins Clear (`s_swamp_telepe` V#4554, 1 in 24). Options: pin earlier (only shrinks the window; the roll happens inside the load), or reset `g_afCloudScroll` on both engines at the weather pin (needs the stand-in and shim to write game memory; Retail address to be found). **2026-12-08 (swamp swing):** two discrete viblivion outcomes — 3 of 45 runs since V3613 (V4554, V4945, V5630) are pixel-identical to one another, with different tree crowns and a shifted cloud layer; the other 42 match V5698. Inputs, shim log, load pause and weather pins identical between passes. Tree mechanism (inferred): refs without a stored seed take `TESObjectTREE::GetRandomSeed` → `Random()`; `BSTreeManager::GetModel` keeps one model per tree type, so the first tree of a type decides the shape of all; `CTreeEngine::Compute` ends with `srand(time(NULL))` (`TreeEngine.cpp:131`), which changes once per second. Correction: V4554 is the tree-plus-cloud outcome, not clouds only. Even the good outcome has one tree type with a different crown from Retail.
