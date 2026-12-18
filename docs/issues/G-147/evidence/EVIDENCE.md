# G-147 evidence: a persistent object moved between worldspaces stays filed under its old cell

- **Fork PR:** [gnarlyman/viblivion#35](https://github.com/gnarlyman/viblivion/pull/35), branch `fix/persistent-fixed-ref-key`, fix `8ad798b`.
- **Builds:** base **164** = upstream main `04cedf5`; fix **250** = `04cedf5` + `8ad798b`. Upstream main is now `07854d1` (#117, #114); neither touches this code, and no upstream PR covers it (checked 2026-12-16).
- **Two effects, two scripts:**
  - **C3, crash on quit:** verdict is the process exit code (`0xC0000374` on the bug, `0` on the fix).
  - **P3, object vanishes from an interior:** verdict is `@expect` (FAIL on the bug, PASS on the fix).

## 1. `@repro` scripts

Both run on `s_repro_idle_long` with `--shim --ini "General:sHarnessConsole=0.5:repro <script>"` (no `--weather-sync`; the scripts set Clear weather where it matters). `--timeout 900` (C3 runs at `--timeout 400` hit the limit while the host was loaded: V#11851 base and V#11890 fix, both `status=timeout`, exit 1, not counted).

### C3: [`../repro/g147_altar_quit.txt`](../repro/g147_altar_quit.txt)

WayshrineAltarAkatosh01Ref (`00175EEA`, Tamriel persistent) is moved next to the player at AnvilCastleGate (`@expect GetInWorldspace AnvilWorld == 1`); the player goes to the altar's home Tamriel cell; the altar is sent to a Bruma chair (`@expect GetInWorldspace BrumaWorld == 1`, `AnvilWorld == 0`). `@keep`, so the harness quit tears down exactly this state.

| Build | Run | Repro.log | Exit code |
|---|---|---|---|
| 164 base | V#11934 | PASS (3/3) | **0xC0000374** |
| 164 base | V#11983 | PASS (3/3) | **0xC0000374** |
| 164 base | V#12008 | PASS (3/3) | **0xC0000374** |
| 250 fix | V#11965 | PASS (3/3) | **0** |
| 250 fix | V#11991 | PASS (3/3) | **0** |
| 250 fix | V#12024 | PASS (3/3) | **0** |
| (164, not counted) | V#11851 | PASS (3/3) | 1: harness timeout at frame 28249 of 40000 (`--timeout 400`), no quit reached |
| (250, not counted) | V#11890 | PASS (3/3) | 1: harness timeout at frame 35162 |

Base fails 3/3, fix passes 3/3 on the same script. Base crash stack (earlier dumps V#11247, V#11251): `_free_base` ← `TESObjectCELL::ClearRefList` ← `~TESObjectCELL` ← `~TESWorldSpace` ← `TESDataHandler::ClearData` ← `TES::~TES`. Earlier runs on the scratch copy of the script agree: 164 V#11247, V#11251, V#11260 crash; 250 V#11255, V#11258, V#11259 clean.

### P3: [`../repro/g147_altar_interior.txt`](../repro/g147_altar_interior.txt)

The altar is put 300 units in front of the TestingHall arrival point with `PositionCell` (`@expect GetInCell TestingHall == 1`); the player goes to the altar's home Tamriel cell and comes back with `coc TestingHall`. Checks: `@expect 00175EEA.GetInCell TestingHall == 1` and `@expect 00175EEA.GetInWorldspace Tamriel == 0`.

| Build | Run | Repro.log | Values at the end | Exit |
|---|---|---|---|---|
| 164 base | V#11760 | **FAIL** (1 passed, 2 failed) | `GetInCell TestingHall = 0`, `GetInWorldspace Tamriel = 1` | 0 |
| 164 base | V#11838 | **FAIL** (1 passed, 2 failed) | same | 0 |
| 164 base | V#11910 | **FAIL** (1 passed, 2 failed) | same | 0 |
| 250 fix | V#11786 | PASS (3 passed) | `GetInCell TestingHall = 1`, `GetInWorldspace Tamriel = 0` | 0 |
| 250 fix | V#11857 | PASS (3 passed) | same | 0 |
| 250 fix | V#11933 | PASS (3 passed) | same | 0 |

Screenshots at the end (`Repro_hall_return.png`): [base](p3_b164_V11760_hall_return.png), the hall is empty; [fix](p3_b250_V11786_hall_return.png), the altar's rim is in front of the player (the altar stands low at the floor, so only its rim shows in this view).

## 2. Scenarios with Retail parity

Two scenarios, typed console steps from `weye.ess`, run with `vibqa sweep --shim --weather-sync --parallel-viblivion 1 --parallel-retail 1` (reports `sweep_b164g147.json`, `sweep_f250g147.json` in `E:\ViblivionQA\scratch\evid_crash\`).

**Why the scenarios use a different altar.** With the Akatosh altar of the `@repro` scripts, Retail never finishes the load into the altar's home area (cell `000080E9`): R#11978 (C3), R#12036 (P3), R#12070 (C3 via `player.moveto 0005214A`) and the control [`s_g147_ctl_noaltar`](../../../../scenarios/scripts/s_g147_ctl_noaltar.txt) R#12048, which does not touch the altar, all stop about 100 frames after the teleport with Retail not responding (no frames for minutes; killed or timed out). So that is a Retail-under-harness loading hang at that place, unrelated to G-147. The scenarios therefore use **WayshrineAltarJulianos04Ref `00176027`** (Tamriel persistent activator, home cell 3,17 near the Imperial City), and "visit the old cell" is `player.moveto 00009E4B` (Imperial City stables marker, one cell away, so the altar's cell is loaded). Same code path as the `@repro` scripts.

| Scenario | Build | Run | Exit code | Comparison vs Retail | What the shots show |
|---|---|---|---|---|---|
| [`s_g147_altar_quit`](../../../../scenarios/scripts/s_g147_altar_quit.txt) | Retail | R#12087 | 0 | reference | Anvil, Imperial City stables, Bruma: no altar in front of the player in Bruma ([R f3681](c3_retail_R12087_f3681_bruma.png)) |
| | 164 base | V#12093 | **0xC0000374** (stack `ClearRefList` ← `~TESWorldSpace`) | not scored (crash; 3/3 shots taken) | same as Retail: no altar in Bruma ([base f3681](c3_b164_V12093_f3681_bruma.png)) |
| | 250 fix | V#12099 | **0** | PARTIAL_MATCH: headline 93.08 %, visual 86.3 %, state 99.81 % | **the altar stands in front of the player in Bruma** ([fix f3681](c3_b250_V12099_f3681_bruma.png)) |
| [`s_g147_altar_interior`](../../../../scenarios/scripts/s_g147_altar_interior.txt) | Retail | R#12092 | 0 | reference | altar rim in the hall at first ([R f1917](p3_retail_R12092_f1917_hall_first.png)), **gone** on return ([R f3119](p3_retail_R12092_f3119_hall_return.png)) |
| | 164 base | V#12095 | 0 | PARTIAL_MATCH: headline 94.08 %, visual 88.24 %, state 99.89 % | gone on return, like Retail ([base f3119](p3_b164_V12095_f3119_hall_return.png)) |
| | 250 fix | V#12101 | 0 | PARTIAL_MATCH: headline 94.01 %, visual 88.1 %, state 99.88 % | **still there** on return ([fix f3119](p3_b250_V12101_f3119_hall_return.png)) |

Rim metric ([`../repro/g147_ring_metric.py`](../repro/g147_ring_metric.py), share of bright floor pixels where the rim stands; threshold 0.08):

| Shot | Retail R#12092 | 164 V#12095 | 250 V#12101 |
|---|---|---|---|
| hall_first (f1917) | 0.161 RIM | 0.168 RIM | 0.168 RIM |
| hall_return (f3119) | **0.001 empty** | **0.001 empty** | **0.168 RIM** |

**What this says about Retail.** Retail has the same bookkeeping bug: an object moved this way does not show where it was sent (C3, Bruma) and leaves the interior (P3), exactly like base 164. Retail does not crash at quit (its allocator does not catch the double free, or the free happens in a different order); 164 does. The fix removes the crash **and** changes the visible outcome: the altar now appears in Bruma and stays in the hall. So for the crash the fix is clearly right; for the visible state the fix intentionally differs from Retail (an Original Oblivion bug). The lead should say so in the PR.

## 3. Standalone `Oblivion64.exe` steps

**Crash on quit (C3).** From any save, in the console:

```
tgm
coc AnvilCastleGate
prid 00175EEA
moveto player 0 400 0
player.PositionWorld -30314 -14660 5400 0 Tamriel
prid 00175EEA
moveto 00003467 0 200 0
```

Wait for each load to finish before the next line. Then quit the game. **Bug:** the game crashes while closing (`0xC0000374`). **Fixed:** it closes normally.

**Object leaves an interior (P3).** From any save:

```
coc TestingHall
prid 00175EEA
PositionCell 255 -1362 -258 0 TestingHall
player.PositionWorld -30314 -14660 5400 0 Tamriel
coc TestingHall
00175EEA.GetInCell TestingHall
```

**Bug:** the Akatosh wayshrine altar that was put in front of you in the hall is gone when you return, and the last line prints `0`. **Fixed:** it is still there and the last line prints `1`.

## 4. Confidence

**Medium.**
- Crash: base fails 3/3 (`0xC0000374` at quit, C3: V#11934, V#11983, V#12008; scenario V#12093) and the fix passes 3/3 (V#11965, V#11991, V#12024; scenario V#12099). Objective (exit code and stack). Retail does not crash either. On the crash alone this meets High.
- P3 (object vanishes from an interior): base fails 3/3, fix passes 3/3 on `@expect`; the rim metric agrees with a clear margin (0.001 vs 0.168).
- Why not High: **Retail shows the same visible bug as base** (the altar is not in Bruma in C3 and is gone from the hall in P3, R#12087, R#12092). So the fix deliberately goes beyond Retail on the visible state; it does not "match Retail". The PR should say that it also fixes a vanilla bug, or the lead should decide whether the visible change is wanted.
- The scenarios use the Julianos altar, not the Akatosh altar of the `@repro` scripts, because Retail hangs while loading the Akatosh altar area (see section 2).

## 5. Remaining doubts

- The PR also leaves moves within one worldspace alone (Retail logic keeps the stale entry until a load; see the issue README). Not re-tested here.
- Followers walking through a door, and horses, were not reached (issue README).
- Other fixed types (doors, containers other than `00002902`, furniture) follow the same code path but were not all run; P2 (container) was run earlier: 164 V#11275 crash, 250 V#11272 clean.
