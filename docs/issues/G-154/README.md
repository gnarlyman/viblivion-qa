# G-154: Crash 0xC0000005 on load and quit (candidate)

_Numbered G-137 locally until 2026-12-19; renumbered on merge because main already used G-137._

The Rest/Wait crash [G-137](../G-137/README.md) was fixed by [#122](https://github.com/new-coke/viblivion/pull/122) (`3893fa6`). Its fader stack differs from these quit dumps. Neither that change nor [#144](https://github.com/new-coke/viblivion/pull/144) establishes a fix here.

**Upstream check · 2026-12-20 (dumps)** — **Still crashes on a build with all of `main`: not fixed by #112, #122, #127, #129 or #115.** Build 323 (`971ad24`, PR #115 on top of current `main`; `971ad24..origin/main` is empty) wrote 5 shutdown dumps in 103 AI sessions. Symbolized with the build PDB:
- **4 dumps** (`f3d7`, `d37f`, `5108`, `d1f9`) crash at `Oblivion64+0x6b1ac` = `NiPointer<NiD3DPass>::~NiPointer` (`NiSmartPointer.h:37`), during CRT static teardown.
- **1 dump** (`1c99`) crashes at `+0x5f47f6` = `NiDX9Renderer::PurgeVertexShader` (`NiD3DVertexShader.cpp:69`), from a `NiD3DVertexShader` deleting destructor, also at teardown.

Build 135's `+0x6aecc` resolves to the same `NiPointer<NiD3DPass>` destructor. So the quit crash is a static `NiD3DPassPtr` released after its pass, and the renderer, are already gone. The candidates are the static pass arrays: `Lighting30Shader::spPass[54]`, `ShadowLightShader::spPass[]`, `PrecipitationShader::spPass[1]` and `BSShader::null`. It is not the shim. Retail comparison is still needed (vanilla may crash on exit too). No open PR touches these. The mid-play door crash (`75bb`, below) left no dump and is unattributed.

**Classification:** Candidate Game Issue (`viblivion`) or QA Shim (`vib_sdl2_shim`). Unverified.
**Found:** 2026-12-18 by the read-only audit of the AI-play save tree (5,746 nodes, build 135 `main-5a9f1a0-play`).
**Status:** Candidate. No crash dump exists, and Retail has not been compared.

## Evidence

The audit found 7 of 667 sessions with a recorded exit code of `3221225477` (`0xC0000005`, access violation). All 7 are from 2026-12-16 UTC, alongside 307 clean exits that day; none have happened since. Host load was normal (0-7 games running), and the crashes span three shim versions.

**On load (1).** `L5_terra_100` loaded node `L5_terra_92_t02248`:
- `result.json`: `stop_reason: game_exited`, `detail: exit code 3221225477 before obs 0` (checked).
- `Harness.log` ends at `102.067 in world` / `player at 395 260 -0 (cell 0,0)` (checked): the game crashed right after the load completed.
- The same node loaded fine in `L5_terra_99` and `L5_terra_102`, so the save is not corrupt.

**On quit (6).** `20261216_033953_7a20`, `20261216_071458_2ed5`, `L5_terra_41`, `L5_terra_89`, `MG_wait_02`, `L5_terra_01`:
- Each exited `3221225477` 10-24 s into the quit.
- Five also logged `clean_exit: true`. `L5_terra_01` was killed after 30 s.
- Most `vib_stdout.log` files end at the `RenameGameHook: .\Saves\quicksave.ess -> ...bak` lines.

`E:\ViblivionQA\dumps` holds no dump from those times, and the sandboxes were deleted.

## Dump setup (checked 2026-12-18)

WER LocalDumps is on for `Oblivion64.exe`: `DumpFolder E:\ViblivionQA\dumps`, `DumpType 2` (full) and `DumpCount 10`. WER replaces the oldest dump once there are 10, which is why the 12/16 crashes have none.

The folder now holds 10 dumps from 12/16 9:19 PM to 12/17 9:32 PM local, 0.7-0.96 GB each. Their PIDs match no play session manifest, so they most likely come from sweeps or scenario runs. They have not been examined yet.

E: has 44 GB free. On 2026-12-18 `DumpCount` was raised from 10 to 100 at the user's request. At about 0.8 GB per dump, 100 dumps would take about 80 GB, more than is free, so watch the disk.

Since 2026-12-18 a play session moves its game's dump into `<session>/crash/` on a crash exit, and records it as `crash_dump` in the game stop info (`test_play_crash_dump.py`). Rotation can no longer lose it.

## What would confirm it

1. Keep crash dumps on and inspect the next occurrence.
2. Reload `L5_terra_92_t02248` and quit about 20 times, with and without `--shim`.
3. Run the same quit loop on Retail `Oblivion.exe`. Vanilla Oblivion is known to crash on exit sometimes, so a Retail match would make the quit crashes a non-issue.

The audit scripts and outputs are in the session scratchpad (`save_audit/crashes.json`). Load records missing for crashes are tracked separately in [AI-253](../AI-253/README.md).

## Dumps captured 2026-12-19 (build 135 `main-5a9f1a0-play`)

On 2026-12-19, nine play sessions wrote a crash dump to `<session>/crash/` within about 3 s of the game being shut down (session stop, stall or driver failure; never mid-play). All are `0xC0000005`.

| Crash site (RVA) | Count | Sessions | Source |
|---|---|---|---|
| `Oblivion64+0x6aecc` | 8 | `20261219_005800_409d`, `012106_c8ca`, `021940_8ecc`, `033035_8819`, `033035_d0b3`, `062656_cc91`, `080919_b9ab`, `095342_6fd9` | `NiSmartPointer.h:37` (NiPointer release, `mov rcx,[rcx]` on a freed object) |
| `Oblivion64+0x2518bd` | 1 | `20261219_071205_f6db` | `FaderManager.cpp:201`: this is [G-137](../G-137/README.md) (fix in fork PR #23) |

Stack of the `0x6aecc` crash (`20261219_095342_6fd9`, `Oblivion64.exe.26528.dmp`; lines resolved with dbghelp against the build PDB):

```
00 Oblivion64+0x6aecc   NiSmartPointer.h:37            NiPointer<T> release (object already freed)
01 Oblivion64+0x7e22f2  (no public symbol)             compiler-generated dynamic atexit destructor of a global NiPointer
02 Oblivion64+0x80bd96  ucrt onexit.cpp:204
04 Oblivion64+0x80be71  ucrt onexit.cpp:160
05 Oblivion64+0x80af0a  ucrt exit.cpp:230
07 Oblivion64+0x80b007  ucrt exit.cpp:199
08 Oblivion64+0x7e3044  exe_common.inl:295             main returned, CRT runs static destructors
```

**Reading:** after `WinMain` returns, the CRT destroys a global `NiPointer<...>` whose object has already been freed during engine teardown (static-destruction order). This is a quit-time crash, the same class as G-137. Players see a crash (WER) on exit; it does not affect play.

**Next:** name the global (resolve frame 01's private symbol, e.g. `ln` with a PDB-loaded cdb session or a `SymEnumSymbols` scan near RVA `0x7e22f2`), and compare quitting on Retail `Oblivion.exe` (vanilla is known to crash on exit sometimes).
## More cases

- **2026-12-20 06:24 UTC, build 323 (main + PR #115).** DeepSeek `20261219_230557_75bb` exited `3221225477` before obs 1817, right after `activate` on load door `00007DE0` ("Door to The West Weald") in Skingrad (cell `0x0000A7E7`). This one was a door transition, not a load or a quit. Game pid 15568 left no dump in `E:\ViblivionQA\dumps` (the newest is from 19:57 local).
  - **Correction 2026-12-20:** it did leave a dump. The session had moved it to `20261219_230557_75bb\crash\Oblivion64.exe.15568.dmp`. It is not G-154: it crashed while saving, in `ExtraDataList::GetSaveSize`. Now tracked as [G-156](../G-156/README.md).

## Dump triage · 2026-12-20

The triage matched all 46 dumps in `E:\ViblivionQA\dumps` and 17 more in session folders to their runs and sessions, and symbolized each against its own build. It also read the Application Event 1000 records, which give the fault offset even when the dump is gone.

- **The seven 2026-12-16 crashes are three issues.** This comes from the Event 1000 offsets, symbolized with the build 135 PDB.
  - 4 are this issue (`0x6aecc`): `7a20`, `L5_terra_41`, `2ed5` and `L5_terra_89`.
  - `MG_wait_02` and `L5_terra_01` are [G-137](../G-137/README.md) (`RemoveFader`), fixed by #122.
  - `L5_terra_100`, the "on load" crash, is [G-104](../G-104/README.md) (`IsAttachedToLight`).
- **Group A, `NiPointer<NiD3DPass>::~NiPointer+0xc` at quit:** 14 crashes on builds 135 and 323. Group B, `PurgeVertexShader`: 1 crash on build 323. Two more build 135 sessions belong here: `20261218_160217_8aed` and `20261218_160217_11e1`.
- **Each group-A crash wrote two dumps.** After the first fault in the static-array destructor, the CRT keeps destroying the remaining elements, faults again, and WER writes `Oblivion64.exe(1).<pid>.dmp` 1-7 s later. That explains the 15 `(1)` dumps in the folder. AI play now keeps both ([H-508](../H-508/README.md)).
- **Why the 12-16 dumps were lost:** `DumpCount` was 10 until 2026-12-18, so WER deleted the oldest dumps.
## Repro attempt · 2026-12-20 (build 337 = `origin/main` `515fed2`)

- **AI session rate:** build 323 had 6 crashes in 104 sessions (5 at quit, plus the G-156 door crash). Build 135 had 18 in 945. About 530 ordinary scenario runs on builds 322 and 323 had no quit crash.
- **Pattern:** the quit crash needs long, wide exterior play. On build 323:
  - Under 300 s of play: 0 of 47 sessions crashed.
  - Over 800 s with fewer than 20 cells visited: 0 of 57.
  - Over 800 s with 30 or more cells visited: 9 of 39 (23%).
  - Only `field_training`, `kvatch_gear` and one `mages_guild` session crashed. The short goals (`new_game`, `weye_exit`, `find_heir`, `go_fish`) never did.
- **Which pointer (dumps, build 323 PDB):**
  - `f3d7` and `5108` crash on the last element (index 27 of 28) of `g_aspSpeedTreeBranchPasses`.
  - `d37f` and `d1f9` crash on the last element (index 53 of 54) of `Lighting30Shader::spPass`.
  - The pass memory being released is unmapped in each dump.
- **Likely mechanism (from the source, not patched):**
  - `NiDX9RendererSDM::Shutdown` → `NiD3DShader::ShutdownPools` → `NiD3DPass::ShutdownPools` frees the pass pool.
  - The shader destructors that would null these static arrays run later, if at all. The CRT static teardown then releases dangling `NiD3DPassPtr`s and faults.
  - Candidate upstream fix: destroy the shaders before the pool shutdown, or null the static pass arrays in `ShutdownPools` before `delete ms_pkPassPool`.
- **Scripted repro did not reproduce: 0 of 40.**
  - [`s_g154_hops40_s1.txt`](s_g154_hops40_s1.txt): load `weye`, `coc WeyeExterior`, `player.positionworld` hops through exterior waypoints taken from the crashed sessions, then a normal quit.
  - 32 runs with about 40 cells and 18k frames each: all exit 0, run ids 13454-13544.
  - 8 runs of [`s_g154_hops160_s1.txt`](s_g154_hops160_s1.txt) with 160 hops and about 36k frames: all exit 0, run ids 13554-13566.
  - The upper bound is about 7% at 95% confidence. The crashed AI sessions ran much longer and included combat.
- **Retail comparison: not possible through the harness.** The Retail stand-in ends the run with `ExitProcess` from Present, so CRT static teardown never runs (R#13570 exit 0 means nothing here). It needs a real `qqq` on `Oblivion.exe` after a long session.
- **Verdict:** open, unverified on `main`. The likely cause is a destruction-order bug in game code.

## Root cause and deterministic repro · 2026-12-20 (`origin/main` `515fed2`)

**Verdict: cause confirmed in source and dumps; deterministic crash reproduced on `main` with a test trigger; fork fix passes.** Game Issue (`viblivion`) / `Rendering / Vulkan / Shader` (quit-time teardown order).

**Mechanism (`515fed2`):**
- Quit runs `Renderer::Kill(true)` (`Main.cpp:5349`) → `BSShaderManager::Free(true)` (`BSShaderManager.cpp:1250-1268`). A shader slot whose shader still has more than one reference only logs "Shader %i is leaking"; the shader is **not destroyed**.
- Each shader destructor empties its static arrays (`Lighting30Shader.cpp:1280-1291`, `SpeedTreeBranchShader.cpp:795-802`, `ShadowLightShader.cpp:3581-3590`, ...). A leaked shader never runs it.
- `NiStaticDataManager::Shutdown` (`Main.cpp:5352`) → `NiDX9RendererSDM::Shutdown` (`NiDX9RendererSDM.cpp:157`) → `NiD3DPass::ShutdownPools` (`NiD3DPass.cpp:575-579`) deletes the pass pool (`new NiD3DPass[n]` containers, CRT heap on x64). The renderer is released by `Renderer::Kill`.
- After `WinMain` returns, the CRT destroys the still-filled static arrays: `NiPointer<NiD3DPass>` → `DecRefCount` on freed pass memory (`+0x6b1ac`), or `NiPointer<NiD3DVertexShader>` → `NiDX9Renderer::PurgeVertexShader` on the freed renderer (`+0x5f47f6`).
- "Last element": the `eh vector destructor iterator` walks from the end, so `[n-1]` is released first and faults first.
- Exposed static arrays: `Lighting30Shader::spPass[54]`, `::spVertexShader[32]`, `g_aspLighting30PixelShadersA/B[39]`, `ShadowLightShader::spPass[]`, `::pVertexShader[129]`, `::pPixelShader[]`, `PrecipitationShader::spPass[1]`, `::spVertexShader[4]`, `::spPixelShader[2]`, `g_aspSkinPasses[20]`, `g_aspParallaxPasses[60]`, `g_aspSpeedTreeBranchPasses[28]`.

**Dumps (build 323 PDB, cdb):**
- `1c99` (`PurgeVertexShader`) is the **same root cause**: CRT array destructor over `Lighting30Shader::spVertexShader`, element 31 of 32; the vertex shader's renderer is unmapped. All 54 `Lighting30Shader::spPass` entries are still set.
- `d37f`: only the Lighting30 arrays are set; every other static array is null (those shaders were destroyed). `5108`: all 28 `g_aspSpeedTreeBranchPasses` set.
- **What leaks the shader** (memory scan for references to the shader object):
  - `d37f`, `1c99`: `Lighting30Shader` is held by 20 live `NiTriShape`s named `BodyBox*:0` and `Bip01 ectoplasm:0`, i.e. two ghost creature meshes (`Creatures\Ghost\Skeleton.nif`) still alive at quit.
  - `5108`: `SpeedTreeBranchShader` is held by 80 live `NiTriStrips` (tree branches).
  - `d1f9` is inconclusive (holder names unreadable); in `f3d7` the static-data region reads as garbage.
- So the rare part is the **leak**: some geometry outlives `delete tes` after long exterior play. Once a shader leaks, the crash is close to certain (below). The unmapped-memory theory was secondary.

**Deterministic test.** Fork diagnostic branch `diag/g154-static-pass-report` (`205c9f6`):
- `G154.log` lists the slots still referenced at `Free`, and every static entry still set after `Renderer::Kill` and after `NiStaticDataManager::Shutdown`.
- `VIBLIVION_G154_HOLD=4,26` keeps one extra reference on slot 4 (`SpeedTreeBranchShader`) and slot 26 (`Lighting30Shader`), as the leaked ghost and tree geometry does.
- Scenario `s_walk`, `--shim`:

| Arm | Build | Exit | `G154.log` after Shutdown | Runs |
|---|---|---|---|---|
| main + hold | 340 (`205c9f6`) | **4/4 `0xC0000005`** | 173 entries set | V#13584-13587 |
| fix + hold | 341 (`756520f`) | **4/4 exit 0** | 0 | V#13590-13593 |
| main, no hold | 340 | 2/2 exit 0 | 0 | V#13594-13595 |

- The main+hold dumps match the AI sessions: `NiPointer<NiD3DPass>::~NiPointer+0xc` with `rbx=0x35` (`Lighting30Shader::spPass[53]`), and `PurgeVertexShader+0x6` with `rbx=0x1f` (`spVertexShader[31]`). `--guard-heap` was not needed.

**Fix prototype** (fork `fix/g154-static-shader-arrays-at-quit`, `e0ff6d2` plus comment reword `24d5ca9`, one file): `BSShaderManager::Free(true)` calls `ReleaseStaticShaderData()` right after the slot loop. It empties every array listed above while the pass pool and the renderer still exist.
- Sweep subset (build 343 = fix only, vs 337 = `main`): 8 scenarios, all 16 games exit 0, verdicts the same per scenario (`s_nitime_sky`/`s_nitime_door_fast` fail on both builds alike; `s_nitime_resume` 99.3% vs 99.62% head, within noise). Fix V#13605-13613, main V#13614-13621. No regression seen.

**Limitations:**
- The trigger is synthetic. A natural scripted leak was not found: placing two `CreatureGhost` and two `SummonGhost` with `placeatme` and then `killall` gave no leak (V#13598-13601). The screenshot showed the inn interior with no ghost in view, so this probe is inconclusive.
- Why ghost and tree geometry outlives `delete tes` is a separate leak, still open.
- Vanilla has the same order: `Free` is PC1.2.1 `0x007B8530`, and the `WinMain` tail is the same. Its x86 pool memory sits in Bethesda's `MemoryHeap`, which stays mapped until the end, so the stale release is probably silent there. Not tested on Retail.

The geometry leak that leaves the shader referenced at quit is tracked as [G-163](../G-163/README.md).

## Six more on build 359 (2026-12-24)

AI play sessions `life_01_011`, `life_01_015`, `onward_try_019`, `onward_try_038`, `onward_try_047` and `shara_after_060`
crashed on quit at `Oblivion64+0x6b1bc`, `NiPointer<NiD3DPass>::~NiPointer+0xc`, called from an array destructor at exit.
Each faulted twice. That is 6 of the 161 finished sessions of the three careers. Dumps:
`F:\ViblivionQA\dumps\kept\<session>\`. Read in full: `onward_try_047` and `shara_after_060`; the others by their offset.

## Again on build 397 (2026-12-27)

`batch1_good_051` (Elara, 34 minutes of play, much of it outdoors between Bruma and Pale Pass) crashed on quit after a normal stop.
Everything had been saved before. Two dumps 3 s apart, both `0xC0000005` at `Oblivion64+0x6be6c` =
`NiPointer<NiD3DPass>::~NiPointer+0xc` (`NiSmartPointer.h:37`), called from an array destructor at exit. The address on the
stack is `g_aspSpeedTreeBranchPasses+0xd8`, its last element. Same cause as before.

- The fix, [fork PR #40](https://github.com/gnarlyman/viblivion/pull/40), is a Draft. So it is not in `integration/qa-live`.
- Dumps: `F:\ViblivionQA\dumps\kept\batch1_good_051\`.

## Twice more on build 397 (2026-12-27, 21:54)
`batch1_good_054` (Elara) and `batch1_knight_055` (Urzara), each after 46 minutes of play, crashed on quit after a normal stop. `batch1_neutral_056`, stopped at the same time after the same playing time, did not. Two dumps each, all `0xC0000005` at `Oblivion64+0x6be6c`, the address of the entry above; the stacks were not read this time. Everything had been saved before, no play was lost.

- Fix still in the Draft [fork PR #40](https://github.com/gnarlyman/viblivion/pull/40).
- Dumps: `F:\ViblivionQA\dumps\kept\batch1_good_054\`, `F:\ViblivionQA\dumps\kept\batch1_knight_055\` (3.3 GB together).

## PR #40 Review, Build `#398` (`qa-live-rc4`), & Build `#397` Dump Symbolization (2026-12-28)

- **Build `#397` (`qa-live-rc3`) quit crashes symbolized (`qa-live-rc3\Oblivion64.pdb`):** All 3 new dumps (`batch1_good_051`, `batch1_good_054`, `batch1_knight_055`) fault identically (`0xC0000005`) at `Oblivion64+0x6be6c` (`NiPointer<NiD3DPass>::~NiPointer+0xc`, `NiSmartPointer.h:37`) walking `g_aspSpeedTreeBranchPasses+0xd8`/`+0xd0` during CRT exit teardown.
- **PR #40 ([`gnarlyman/viblivion#40`](https://github.com/gnarlyman/viblivion/pull/40), `0d5e4003`) reviewed & promoted:** Static-pointer audit of `src/BSShader/` confirmed `ReleaseStaticShaderData()` clears all 6 static `NiD3DPassPtr` arrays (including `g_aspSpeedTreeBranchPasses[28]`), all 7 static shader arrays, and both `GeometryDecalShader` declarations prior to pool/renderer shutdown. Taken out of Draft and labeled `standalone` + `qa-soaking`.
- **Build `#398` (`qa-live-rc4`, `integration/qa-live` @ `6c4746a5`, 41 Ready PRs / 0 drafts) verified:** `lint.py` 0 problems, `pe-audit` OK, `V#15436` (`s_look_around --shim`), `V#15437` (`s_npc_brawl --shim --guard-heap 1`), `V#15441` (`s_tree_canopy_shadow_reset --shim --guard-heap 1`), and `V#15442`/`V#15443` (8-hop exterior forest `@repro` via `s_repro_idle_long`, `--shim --guard-heap 1`, `General:fHarnessQuitAfter=45`) all exited `0` with `clean_quit=True`.
- **Next:** Pending natural long-session AI-play soak on Build `#398` before closing.
