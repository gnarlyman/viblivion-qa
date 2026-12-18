# G-140 evidence: water-entry splash fall-time test `>=` vs Retail `>` (fork PR #26)

- **PR:** [`gnarlyman/viblivion#26`](https://github.com/gnarlyman/viblivion/pull/26), fix `7920d1f` (build 221), base upstream `main` `04cedf5` (build 164).
- **Domain:** Game Issue (`viblivion`), Vanilla Byte-Match. Not player-visible in normal play.
- **Status of this evidence: incomplete.** No in-game difference between `main` and the fix was produced; no scenario was added and no sweep was run (time budget spent on G-105, G-104 and G-84).

## What would differ

`Actor::Update` (`Actor.cpp:16033`) plays the `CWaterHumanoid` splash sound (files `fx\npc\human\splash\`) and a splash particle when an actor enters water with `fFallTime >= 0.5f` (`main`) or `fFallTime > 0.5f` (fix, Retail `0x0060496C`). The two differ only when `fFallTime` is exactly `0.5f` on the frame the actor enters the water.

## Can `fFallTime` be exactly 0.5?

`fFallTime` adds the Havok step time each step (`bhkCharacterController::UpdateDamage`, `fFallTime += StepInfo.m_deltaTime`). Float sums near 0.5 (computed with `numpy.float32`):

| Step | Steps | Sum | Exactly 0.5? |
|---|---|---|---|
| 1/60 (normal 60 Hz; also every step with `bPhysicsInterpolation=1`) | 30 | 0.50000018 | no: `>=` and `>` agree |
| 1/120 | 60 | 0.49999985 | no |
| 1/240 | 120 | 0.49999970 | no |
| 1/50 | 25 | 0.50000006 | no |
| 1/64 | 32 | 0.5 | **yes** |
| 1/30 | 15 | 0.5 | **yes** |

- At 60 Hz the 30th step lands just above 0.5, so `main` and Retail both splash; the 29th is 0.483, so neither does. The boundary is never hit.
- An exact 0.5 needs a step time like 1/64 s, which happens only with `[HAVOK] bPhysicsInterpolation=0` (`iHavokUpdateType` 0 takes one step of the frame time when it is between half and one `fMaxTime`) at 64 FPS, and a fall that enters the water on exactly the 32nd step.

## Attempts (`@repro` scans, not verdicts)

Both on `main` 164 through `s_repro_idle_long` with `--shim --shim-fps 64`, `@fps 64`, `SetNumericINISetting "bPhysicsInterpolation:HAVOK" 0`:

| Script | Run | Result |
|---|---|---|
| `g140_scan.txt`: `setpos z H` above the water at Weye (3650, 64600), H = 60…130, sound counts 0.75 s later | V#11799 | `GetSoundPlaying "*plash*"` = 0 at every height. The player was already swimming, and a swimming actor takes the `IsSwimming()` branch before the splash test, so no splash is expected. |
| [`../repro/g140_scan2.txt`](../repro/g140_scan2.txt): stand on land (2280, 64900, 175), then `setpos` above the water, H = 40…160 step 2, third person, six sound samples 28–48 frames after | V#11980 | `GetSoundPlaying "*plash*"` = 0 at every height (the run hit the harness timeout after the script finished). From H = 122 the player did not reach the water within the samples (`GetPos Z` 141–162). Whether the sound name matches `*plash*` was not confirmed, so this does not show that no splash played. |

The fix build 221 was not run with these scans.

## Earlier evidence (from the PR)

- Retail disassembly: `fld 0.5; fcomp [fFallTime]; fnstsw ax; test ah,5; jp skip` is a strict `fFallTime > 0.5f`.
- No-change check `s_phys_water_plunge_bob_arrow` vs Retail R#9425: V#10830 (`main`) and V#10831 (fix) have identical scores (82.97% headline), one run each.

## Confidence: **Low**

- The fix is a one-character change that byte-matches Retail (proven by disassembly), but no run shows it changing an outcome.
- No `@repro` verdict, no base/fix split, no scenario for this issue.

## Remaining doubts / next steps

- Confirm the splash is detectable at all: drop from a ledge into deep water at 60 FPS with a long fall (>0.5 s) and read `GetSoundPlaying` with the exact sound file name (dump with `GetSoundPlaying ""`), or check the splash particle in a screenshot.
- Then, at `@fps 64` with interpolation off, scan heights 1 unit apart to find the fall that enters the water on step 32, and run that height on 164 and 221.

## Standalone `Oblivion64.exe` steps

None: the two versions differ only when the fall time is exactly 0.5 s, which normal play (60 Hz physics steps) never produces.
