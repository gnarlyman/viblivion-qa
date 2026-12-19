# G-146 evidence: crash on quit after loading a save while a persistent NPC is in another worldspace

- **Fork PR:** [gnarlyman/viblivion#34](https://github.com/gnarlyman/viblivion/pull/34), branch `fix/persistent-ref-world-move`, fix `424f86f`.
- **Builds:** base **164** = upstream main `04cedf5`; fix **243** = `04cedf5` + `424f86f`. Upstream main is now `07854d1` (#117, #114); neither touches this code, and no upstream PR covers it (checked 2026-12-16).
- **Verdict type:** process exit code at the normal quit (`0xC0000374` heap corruption on the bug, `0` on the fix), plus `@expect` lines that check the world state the crash needs.

## 1. `@repro` script

[`../repro/g146_imus_quit.txt`](../repro/g146_imus_quit.txt), run on `s_repro_idle_long` with `--shim --ini "General:sHarnessConsole=0.5:repro <script>"` (no `--weather-sync`; the script sets Clear weather). The harness quits normally at the end of the idle scenario (SDL_QUIT, the same path as closing the window or Quit in the menu).

What it does and checks:
1. Puts Imus the Dull (`00015D9A`, Tamriel persistent) next to the player in Tamriel. `@expect GetInWorldspace Tamriel == 1`.
2. `save g146a`, then `coc AnvilCastleGate` and moves Imus there. `@expect GetInWorldspace AnvilWorld == 1`.
3. `load g146a`. `@expect GetInWorldspace Tamriel == 1` and `AnvilWorld == 0`.
4. The script ends (its teardown reloads its own restore save), and the harness quits.

The four `@expect` lines pass on both builds: the visible world state is the same. The difference is the bookkeeping: on the bug, the load puts Imus on Tamriel's persistent-cell list twice, and the quit frees him twice.

| Build | Run | Repro.log | Exit code | Crash stack (from the dump) |
|---|---|---|---|---|
| 164 base | V#11697 | PASS (4/4) | **0xC0000374** | `_free_base` ← `TESObjectCELL::ClearRefList` ← `~TESObjectCELL` ← `~TESWorldSpace` ← `TESDataHandler::ClearData` ← `TES::~TES` ← `WinMain` |
| 164 base | V#11728 | PASS (4/4) | **0xC0000374** | same |
| 164 base | V#11793 | PASS (4/4) | **0xC0000374** | same |
| 243 fix | V#11698 | PASS (4/4) | **0** | none |
| 243 fix | V#11768 | PASS (4/4) | **0** | none |
| 243 fix | V#11823 | PASS (4/4) | **0** | none |

Base fails 3/3, fix passes 3/3 on the same script. Stacks: [`stacks.txt`](stacks.txt) (from `dump_sigs.py` with the build PDB). Earlier runs on older copies of the script agree: 164 V#11207, V#11213, V#11214, V#11216 crash; 243 V#11210, V#11211, V#11215, V#11212 clean.

Screenshots (`Repro_*.png`): Imus in Anvil before the load ([base](repro_b164_V11697_anvil.png)); after the load both builds show the same Tamriel view ([base](repro_b164_V11697_loaded.png), [fix](repro_b243_V11698_loaded.png)). The crash happens only at quit.

## 2. Scenario with Retail parity

[`s_g146_imus_quit`](../../../../scenarios/scripts/s_g146_imus_quit.txt) types the `@repro` steps into the console from `weye.ess` (`player.PositionWorld 6797 63424 1024 0 Tamriel`, Imus `moveto player`, `save g146a`, `coc AnvilCastleGate`, Imus `moveto player`, `load g146a`). It ends with the normal harness quit, so the viblivion exit code is the verdict; Retail is the reference for the world state and a clean exit. Runs: `vibqa sweep --shim --weather-sync --parallel-viblivion 1 --parallel-retail 1` (reports `sweep_b164g146.json`, `sweep_f243g146.json` in `E:\ViblivionQA\scratch\evid_crash\`).

| Build | Run | Exit code | Comparison vs Retail R#12102 |
|---|---|---|---|
| Retail | R#12102 | 0 | reference |
| 164 base | V#12106 | **0xC0000374**, stack `ClearRefList` ← `~TESWorldSpace` ← `TESDataHandler::ClearData` (same as the `@repro` runs) | not scored (crash; 3/3 shots taken) |
| 243 fix | V#12109 | **0** | DIVERGED: headline 77.06 %, visual 54.2 %, **state 99.9 %** |

The low visual score is the weather after the console `load`: Retail shows a clear sky, both viblivion builds show rain ([Retail](scen_retail_R12102_f03271.png), [base](scen_b164_V12106_f03271.png), [fix](scen_b243_V12109_f03271.png)). Base and fix are identical there, so it is not caused by the fix; it is a separate Retail-vs-viblivion difference (weather restored by a console load) that the lead may want to track. Before the load the shots match: Imus stands on the player in Anvil on Retail and on the fix ([Retail f2752](scen_retail_R12102_f02752.png), [fix f2752](scen_b243_V12109_f02752.png)).

**Scenario development note.** A first version started at the Weye start point (no `PositionWorld`) and used `moveto player 0 200 0`: 164 did **not** crash (V#12074, exit 0; also not with a minute of AI afterwards, V#12094). The `@repro` form (with `PositionWorld` first and a plain `moveto player`) crashes (probe V#12098, then V#12106). The `@repro` check V#12128 (Weye start, no `PositionWorld`) shows why: there Imus does **not** end up in Tamriel (`GetInWorldspace Tamriel` = 0 after `moveto player`), so the save does not hold him in Tamriel and the bug cannot trigger. The `PositionWorld` into Tamriel is required. The standalone steps below use the crashing form.

## 3. Standalone `Oblivion64.exe` steps

From any save, in the console (`~`). Paste with `Ctrl+V` or type line by line:

```
player.PositionWorld 6797 63424 1024 0 Tamriel
prid 00015D9A
moveto player
save g146a
coc AnvilCastleGate
prid 00015D9A
moveto player
load g146a
```

Then quit the game (main menu Quit, or `qqq`). **Bug:** the game crashes while closing (Windows reports exit code `0xC0000374`). **Fixed:** it closes normally. Imus is back in Tamriel after the load on both.

## 4. Confidence

**High.**
- Base fails 3/3 (`0xC0000374` at quit) and the fix passes 3/3 on the same `@repro` script, `@expect` 4/4 on both; the scenario agrees (164 V#12106 crash, 243 V#12109 clean).
- Objective verdict: exit code and crash stack (`_free_base` ← `TESObjectCELL::ClearRefList` ← `~TESWorldSpace` ← `TESDataHandler::ClearData` ← `TES::~TES`).
- Retail compared: same steps, Retail exits 0, and the fix exits 0 with world state 99.9 % (the visual gap is weather after the load and is the same on base).
- Root cause proven by the diagnostic build (V#11232, V#11233): the reference is listed twice in the persistent cell after the load.

## 5. Remaining doubts

- The double free is shown at quit. While playing, the duplicate list entry is invisible; the diagnostic build (V#11232, V#11233, see the issue README) is the only direct evidence of the duplicate during play.
- Only Imus was used. Any persistent actor moved across worldspaces before a load should behave the same (same code path), but no other actor was run.
- Quitting from the main menu after loading a different save, and macOS ([G-125](../../G-125/README.md), same stack), were not run here.
