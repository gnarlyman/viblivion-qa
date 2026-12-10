# ~~H-83: QA Shim — Fixed Virtual Tick Base Wraps `appTimer`, Silencing Every `PlayAfter` Voice Line~~

| Field | Value |
|---|---|
| **ID** | `H-83` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Shim — Fixed Virtual Tick Base Wraps `appTimer`, Silencing Every `PlayAfter` Voice Line |
| **Status** | ~~**FIXED (QA Shim)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Proven by worker a050 with cdb and `VIBQA_AUDIO_LOG` (G-57). `appTimer` is a static initializer (`BSTimer appTimer(GetTickCount())`, `BSTimer.cpp:136`), so it reads the real uptime (~677,000,000 ms) before the shim loads. The shim then gave the main thread a virtual tick starting at a fixed `g_baseTick = 100000`, so `appTimer.GetTime()` = virtual − real start wrapped to ~3.6e9. `AudioManager::UpdateAudio` PLAY_AFTER (`AudioManager.cpp:3693-3739`) stores start times as `SInt32`, so every queued voice start read as negative and never became due. In a cdb run the branch ran ~35,000 times without once firing, and 22 of 25 `PlayAfter` voices never reached `TESGameSound::Play`. The viblivion code matches Retail `0x006AED41`–`0x006AED61` instruction for instruction, so this is not a game defect (it would only bite after ~24.8 days of uptime). It affected every `--shim` run on hosts with less than ~24.8 days uptime. **Fix:** `g_baseTick = GetTickCount64()` (`tools/vib_shim/vib_sdl2_shim.cpp`), so the virtual tick continues from the real uptime. **Determinism check:** `s_dialogue_barter` scored 98.78 on both of two passes (`V#3239` / `V#3241`). Absolute `GetTickCount` values now vary with uptime; the only absolute seeds found are OBSE `init_genrand(GetTickCount())` (`obse.cpp:34`, `Commands_Math.cpp:123`), which only feed OBSE random commands. **Effect:** G-57 and H-56 fixed; crime_bounty 80–82 → 87–90; guard_arrest_jail 90.67 → 91.89. Other dialogue scenarios need a re-sweep.
