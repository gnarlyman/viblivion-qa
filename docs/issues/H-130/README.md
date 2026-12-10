# H-130: Random Streams Can't Be Synced by One Re-Seed: Re-Seeding at World Entry Keeps Retail and viblivion in Step for Only 2 Frames

| Field | Value |
|---|---|
| **ID** | `H-130` |
| **Domain** | Harness / QA Runner & Scripts / QA Shim |
| **Category / Title** | Random Streams Can't Be Synced by One Re-Seed: Re-Seeding at World Entry Keeps Retail and viblivion in Step for Only 2 Frames |
| **Status** | **OPEN — measured; per-frame re-seed untested** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Measured on `s_strafe`, build 53, cdb on both engines. Breakdown of the extra main-thread `rand()` draws: (1) the time-based seed differs (Retail `0x444758E4`, viblivion `0x444758EE`, 10 s apart), which accounts for about 101 of the +113 boot draws; (2) G-74 (x64 hash order), +12 at the same seed; (3) the save-load burst (+43) is mostly knock-on from the boot split (inferred); (4) Retail picks a random main-menu music file at frame 429 that viblivion never picks (it leaves the menu at frame 92; H-121); (5) in-world particle emitters (`NiPSysEmitter::EmitParticles`, cylinder emitter, rotation modifier) fire one frame apart now and then, so only 24 of 120 frames have the same draw sequence. Light flicker matches exactly (12 per frame on both). Background-thread draws are identical on both engines and have their own per-thread CRT state. Retail at a fixed seed repeats exactly, and viblivion's in-world per-frame sequence doesn't depend on the seed. Re-seeding at world entry would hold frames 1–2 only. Re-seeding at the start of every frame might work (untested). Other pre-world gaps measured: the pause starts 8 frames earlier on viblivion, and Retail has a 72-frame stall at the end-of-scenario save that viblivion lacks. One heap-corruption crash (`c0000374`, frame 92, no stack) in 8 viblivion cdb runs; not filed. **Update (G-74 fixed, same seed):** the boot stream matches. The load splits first at Retail's frame-429 `PickRandomFilename` draw (menu path; H-121), then at the `PreLoadMenus` order (H-133). Pre-world draw totals are equal (44,840), so the random state at world entry matches. In-world frames in step: 1 on the default shim (particle rotation modifier at world+2: 6 vs 12 draws); 18 with `--thread-sched`; 18 with all fixes (match through draw #45,472, split when viblivion's emitter fires one frame early). Each engine's in-world pattern doesn't depend on the random state.
