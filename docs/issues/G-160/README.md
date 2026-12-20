# G-160 · Quit crash writing blend settings: null `Setting*` in `Main::~Main`

**Game Issue (`viblivion`) / Teardown** · Open · seen on unoptimized (`/Od`) builds · found 2026-12-20 by dump triage

## Evidence

- V#13372 and V#13374 (build 328) and V#13376 (build 327), the PR #115 market repro on unoptimized builds. All three crashed at quit.
- Site: `Setting::Key+0xa` (Setting.h:95), rva `0x88d6a` (327) / `0x88e8a` (328). PDB GUIDs match.
- Stack ([`stack.txt`](stack.txt)):
  - `Main::~Main+0x51b` (Main.cpp:4532)
  - → `WriteBlendSettings+0xea` (XBlendSettings.cpp:435)
  - → `INISettingCollection::WriteSettings` (XINISetting.cpp:394)
  - → `SettingCollectionList<Setting>::WriteSettings` (Setting.h:367)
  - → `Setting::Key` on a null `Setting*`.
- The PR #115 market report mentions this crash, but the tracker had no row for it.

## Next

- Check whether optimized `main` builds also crash here, or only `/Od` builds.
- Find which blend setting list entry is null at shutdown.

## Repro attempt · 2026-12-20

- **Reproduces only on the `/Od` build.** Same setup as V#13376: scenario `s_repro_idle_long`, `--shim --shim-fps 90 --weather-sync`, `sHarnessConsole=0.8:repro ...\docs\reports\pr115-971ad24\market\day.txt`, `fHarnessQuitAfter=12`, and the other ini overrides of V#13376.
- Build 327 `market115-od-66e2ce459e` (`/Od`, base `66e2ce4`): **5 of 5 crashed at quit**, exit `0xC0000005`: V#13487, 13490, 13495, 13498, 13503.
- Build 337 `g56-main-515fed2` (optimized, current `main` `515fed2`): **0 of 5**, exit 0: V#13493, 13497, 13499, 13502, 13505.
- Crash site on all five dumps (PDB of build 327): `Setting::Key+0xa` Setting.h:95, rva `0x88d6a`, same as before. Matches.
- Verdict: **reproduces on `/Od` (5/5), not in 5 on optimized `main`.** Likely uninitialised or optimiser-dependent memory in a blend-settings list; not isolated further. Low priority for players.
