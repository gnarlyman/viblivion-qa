# #16 full stack (build 207): bisect of the 60 FPS regressions vs main (151)

All runs used the new shim (`VIBQA_SHIM_DLL=E:\ViblivionQA\scratch\shim_skew\new2\vib_sdl2_shim.dll`, sha `24e76c2a`, rt-mode shot sync), vibqa from `wt_qa_followups`, `--shim --weather-sync`, 60 FPS, the same Retail goldens. Scripts: `run_bisect.ps1`, `run_bisect2.ps1`, `chain1.ps1`, `chain2.ps1`; logs and JSON reports: `sweep_<tag>_b<build>.{log,json}`; analysis helpers: `tools\` (`shots.py` per-shot scores, `refpos.py` Retail vs candidate positions, `posdiff.py` per-frame positions, `shift.py` global image shift, `montage.py` side-by-sides).

## Headline vs Retail per build (%)

Builds: 151 main, 165 #113 alone, 147 #115 alone, 175 #16 (#113+#115), 191 #16+#18, 186 #16+#117, 204 #16+#21, 192 #16+#17, 207 the stack. Scratch: 210 = 165 with `VIBLIVION_OPT=RenderThread=0`; 211 = stack with `QFixedStep()` = 16667 µs (local branch `scratch/bisect-step16667` `e0c3dd5`, not pushed); `interp0` = 207 with `HAVOK:bPhysicsInterpolation=0`.

| Scenario | 151 | 165 | 147 | 175 | 207 | 207 interp0 | 211 step16667 |
|---|---|---|---|---|---|---|---|
| s_script_actor_queries | 98.02 | 98.03 | 84.82 | 84.88 | 84.82 | 84.82 | 85.14 |
| s_pr81_icmarket_flicker | 92.80 | **82.55** | 88.57 | 78.20 | 81.12 | 81.12 | 81.28 |
| s_wave2_magic_vampire_shrine | 87.81 | 87.28 | 76.70 | 76.77 | 76.66 | 76.66 | **95.49** |
| s_inn_roxey | 99.27 | 99.27 | 91.64 | 91.62 | 91.81 | 91.81 | **97.96** |
| s_bow_staves | 95.70 | 95.70 | 89.73 | 89.73 | 89.38 | 89.38 | 90.34 |
| s_oblivion_plane | 98.70 | 98.72 | 91.97 | 91.52 | 92.91 | 89.75 | 92.92 |
| s_death_load | 97.13 | 97.11 | 90.98 | 90.99 | 91.08 | 90.96 | 90.69 |
| s_exotic_creatures_weapons | 96.45 | 96.45 | 90.79 | 88.49 | 90.79 | 90.79 | 89.47 |
| s_shadow_fade_check | 94.08 | 92.75 | 89.91 | 87.91 | 89.86 | 89.86 | 89.77 |
| s_wave3_particles_magic_effects | 94.75 | 92.82 | 90.79 | 90.80 | 90.63 | 90.63 | 92.05 |
| s_unlocked_fps_240hz_simulation_parity (60) | 93.83 | 87.54 | 96.69 | 96.68 | 89.90 | 89.90 | 90.46 |

PR-merge builds (3 scenarios): 191, 186, 204 are identical to 175 (pr81 78.2, shadow_fade_check 87.91, 240hz 96.68); 192 (#16+#17) = 81.12 / 85.99 / **89.90**. 210 (#113, render thread off): pr81 **92.80**, shadow_fade_check **94.08**, 240hz 93.83 (= main; first 240hz run V#10669 crashed, see side findings).

Run IDs: 147 V#10568–10591; 175 V#10593–10608; 165 V#10609–10627; interp0 V#10628–10643; 191 V#10644–10646; 186 V#10651–10653; 204 V#10656–10658; 192 V#10662–10664; 210 V#10669–10671, V#10677; 211 V#10691–10706; main and stack reference runs as in `cb_151_full_rerun.json` (main V#10488–10500, stack V#10471–10487). Repeats (H-31): the stack has 3 runs per scenario (V#10288-range, V#10471-range, interp0) and 147/175 reproduce the stack to within 0.5 pp in 9 of 11 scenarios; 191/186/204 repeat 175 bit-for-bit on their 3 scenarios. Single runs: 192 and 211 (both deterministic elsewhere, still single).

## Group 1: #115 fixed 60 Hz tick (9 scenarios) -> Retail-parity knife edges, not a player defect

Scenarios: actor_queries, vampire_shrine, inn_roxey, bow_staves, oblivion_plane, death_load, exotic_creatures, wave3 (and the later shots of shadow_fade_check / pr81).

- **Culprit:** #115 (`769d55b`, carried by #16). #115 alone (147) reproduces the stack within 0.5 pp; #113 alone (165) is at main. Not render interpolation: `bPhysicsInterpolation=0` gives the same scores and the same trajectories.
- **Mechanism:** each tick sets `appTimer.fDelta = fFixedStep` (`src/Oblivion/Misc/Main.cpp:3092`, `bhkWorld::QFixedStep()` = `1.0f/60.0f`, `src/BSHavok/bhkWorld.cpp:270`). Main and Retail advance animations, scripts and Havok by the frame's own clock step (under the shim 17/17/16 ms per frame, visible as 3.12/2.94/3.12 u walk steps on main vs a constant 3.06 u on #115). The totals match, but the sub-millisecond phase differs, so float edges fall on other frames. This is the same class as G-67 / H-109 (already closed there as a harness/clock artifact).
- **Evidence:**
  - `s_death_load`: 6-frame W tap. Retail and main glide 4.9 u after release (1.91, 1.52, 1.02, 0.41, 0.07); #115 builds stop on the release frame (Retail -125.5, main -125.58, 147/207/interp0/211 -130.4). This is exactly G-67: the release lands on the frame where the walk's 0.1 s fade-in ends, and the float compare in `NiControllerSequence::Update` picks stop or slide.
  - `s_inn_roxey`: main stops dead at script frame 2002, #115 moves 2 more frames and then creeps 0.03–0.06 u/frame for ~170 frames (drift vs Retail up to 3.7 u); shots f2911/f2979 75% vs 99%.
  - `s_script_actor_queries`: `player.PushActorAway player 10` (script 16555) resolves one frame later on #115 and leaves yaw 3.0° instead of Retail/main 9.9°, so the final 90-frame walk heads elsewhere (end drift 9.15 u). The mid-scenario 87% shots are the first-person bow idle at a different phase (`cmp_10489_10471\diff_f12231.png`), positions identical.
  - `s_wave2_magic_vampire_shrine`: the feed sequence runs later on #115, so the "hunger satisfied" MessageBox opens after the script's dismiss click and stays open for ~380 frames (box visible in every later shot until the bed activation). With the step set to 16667 µs (211) the scenario goes to **95.5%** (better than main's 87.8%), and inn_roxey goes to 98.0%: the step length alone decides these two.
  - bow_staves, exotic_creatures, wave3, oblivion_plane: state ~unchanged, visual drops are first-person weapon/staff and creature animation phase (`g1_bow_staves_f4784.png`). 211 does not recover them, so the per-frame 17/17/16 phase pattern matters, not just the step length.
- **Classification:** Non-Issue for players (each outcome is valid vanilla behaviour; which one happens depends on sub-ms clock phase, as on real hardware). It is a Retail-parity cost of #115's design. Not filed as a game bug. Harness consequence: scenarios with frame-exact taps/clicks (`s_death_load` W tap, vampire dismiss click, roxey stop) will keep scoring ~7–11 pp lower on any #115 build. Suggested QA follow-up (harness only): mark these as #115-sensitive, or move the vampire dismiss click later (the scenario is fragile: the box must open before the click), rather than chase a game fix.
- Images: `img\g1_death_load_f3460.png`, `img\g1_actor_queries_f17891.png`, `img\g1_bow_staves_f4784.png`, `img\g1_vampire_f5327.png`, `img\g1_vampire_f5327_step16667.png`, `img\g1_roxey_f2911_step16667.png`, plus per-scenario Retail/main/stack `img\s_*_rms.png`.

## Group 2: #113 render thread, first third-person frames after a console turn (pr81, shadow_fade_check)

- **Culprit:** #113 (165 alone: pr81 f1827 32.8%, shadow_fade_check f1827 45.6% vs main 90.2 / 95.5). Same on 175, 191, 186, 204, 192, 207 and 211. With `RenderThread=0` (210, V#10670/10671) both scenarios return exactly to main (92.80 / 94.08). Not #117 (186 = 175), not #18 (191 = 175).
- **What is seen:** shot t0 is 8 frames after the console closes following `player.setangle z 184.47` in third person. The player state (pos, yaw) is identical on main and #113 (`shim_state.jsonl`), but on #113 the third-person body is already shown turned toward the new heading and the chase camera framing differs; by ~60 frames later it converges (t2+ 96–99%). Rest of the run matches main. `rt_mode=true`, `shot_sync_timeouts=0`.
- **Classification:** #113 (game, render-thread presentation) — **unverified whether the game shows this to a player or the rt-mode capture pairs the shot with a different frame**. Cosmetic and transient either way (a few frames after closing the console). Next step if wanted: a 1-frame-spaced shot burst around console close on 165 vs 210.
- pr81's later shots (f1857/1887) and shadow_fade_check t1+ carry the group-1 #115 delta (147: 84–92%).
- #21 (204) removes G-136's "Loading area" but does not change these scores (78.2 on 175 and 204, old- and new-shim alike).
- Images: `img\g2_shadow_fade_check_f1827.png` (Retail/main/165/147/stack), `img\g2_pr81_f1827_rt0.png` (render thread on vs off), `img\s_shadow_fade_check_f1887_4way.png`.
- The README's "stack stone/ground more purple" in pr81 is this camera/framing difference (global edge diff in `cmp_6286_10485\diff_f01827.png`), not a lighting change; #117 and #18 do not move the score.

## Group 3: #17 (fork fix G-131/G-135) in s_unlocked_fps_240hz_simulation_parity at 60

- **Culprit:** #17 `020fa69` (`3b8fd81` + G-135). 175/191/186/204 = 96.68; 192 (#16+#17) = 89.90 = stack.
- **What changes:** drift vs Retail stays ≤0.3 u on 175 but grows to 1.2–2.9 u on 192/207 during the sprint and sneak segments (keys 743–1262 in `refpos.py 5540 10494 10602 10664`); shots f3766–f5242 drop 8–25 pp (`img\g3_240hz_f4637.png`).
- **Mechanism (likely):** #17 changes how `fCellAppTime` advances (double remainder accumulator, `src/TESShared/TES.cpp` `TES::UpdateCellAnimations`, and the ≥16384 s rebase on load in `TES::LoadGame`). Retail accumulates float32 directly, so cell-animation time and anything keyed to it drifts from Retail's phase. G-131 already notes "small Retail-parity shifts in ambient animation phase" for #17. Not traced to the player movement path.
- **Classification:** fork fix #17, intended deviation from vanilla float accumulation (fixes the real freeze bug G-131). Retail-parity cost, not a player defect. Worth one line in the #17 PR: it moves this scenario 96.7 → 89.9 at 60 FPS. Main itself is 93.8 here, and #113 alone is 87.5, so this scenario is phase-sensitive in general.

## Not regressions / low priority
- `s_probe_combat_00038176_00022ff6` (78.1 → 74.1): combat RNG scenario, DIVERGED on both, not bisected.
- `s_unlocked_fps_240hz_simulation_parity` is meant for 240 FPS, where the stack wins (98.8 vs 88.1 in the parent README).

## Side findings
- **Crash at quit (V#10669) is G-53, already fixed on `main` by #112 (`30628bd`):** symbolized dump `HEAP_CORRUPTION_ACTIONABLE_BlockNotBusy_DOUBLE_FREE`, main thread `WinMain` → `TES::~TES` → `TESDataHandler::ClearData` → `~TESWorldSpace` → `~TESObjectCELL` → `ClearRefList`, freeing persistent deleted ref `FF000903` (base `000C8924` SummonScamp) a second time; same stack in all 5 dumps. #113 (`45bbd7e`, based on `5a9f1a0`) predates #112. `s_unlocked_fps_240hz_simulation_parity` crash rates: 210 (#113, RenderThread=0) 4/10 (V#10752, V#10756, V#10779, V#10785) + V#10669; 165 (#113, render thread on) 1/10 (V#10805); 216 (#113 + #112 cherry-picked, RenderThread=0, local control `a800955`) 0/12 (V#10786–V#10819); `main` 164 0/10; #16 175 0/20 (render thread on and off; lacks #112 too, likely timing). Fix: rebase #113 / #16 onto `main`. Notes: `E:\ViblivionQA\scratch\crash10669\` (local).

## Housekeeping
- Scratch builds: 210 `scratch-rt0-pr113-45bbd7e` (copy of 165's folder), 211 `scratch-step16667-8fae465` (worktree `E:\ViblivionQA\worktrees\wt_bisect_step16667`, local branch `scratch/bisect-step16667` `e0c3dd5`, QA-only change, not pushed).
- No `status='running'` rows left by these sweeps (the rows open at the end belong to another worker's `s_pr16_mouselook_pan` runs).
- No tracker rows edited (both trackers are in other working trees). Suggested rows: group 1 as a note under G-67/H-109 ("#115 fixed tick reintroduces the clock-phase edge; 9 scenarios -7..-11 pp at 60 FPS; step 16667 µs restores vampire and roxey"), group 2 as a new #113 candidate (unverified, cosmetic), group 3 as a note on G-131/#17.
