# G-145 evidence: loading a save with an arrow stuck in a target whose plugin was removed crashes (x64)

- **Fork PR:** [gnarlyman/viblivion#33](https://github.com/gnarlyman/viblivion/pull/33), branch `fix/arrow-collidee-load`, fix `d5513f8`.
- **Builds:** base **164** = upstream main `04cedf5`; fix **238** = `04cedf5` + `d5513f8`. Upstream main is now `07854d1` (#117, #114); neither touches `ArrowProjectile`, and no upstream PR covers it (checked 2026-12-16).
- **Verdict type:** process exit code (`0xC0000005` during the load on the bug; `0` on the fix), the crash stack, and `@expect` lines after the load (only reachable on the fix).

## 1. `@repro` script

[`../repro/g145_arrow_plugin_load.txt`](../repro/g145_arrow_plugin_load.txt), run on `s_repro_idle_long` with `--shim --ini "General:sHarnessConsole=0.5:repro <script>"` (no `--weather-sync`).

Input save: [`../repro/x64plug.ess`](../repro/x64plug.ess), made by run V#11196 (build 164 **with** `x64ArrowTarget.esp` loaded, [`plug_shoot.txt`](../repro/plug_shoot.txt)): one arrow stuck in the plugin's actor `0B000800` in WarehouseLock. These runs load it **without** the plugin (the normal harness Data). The save is staged beside `weye.ess` by the scratch hook [`../repro/g145site/sitecustomize.py`](../repro/g145site/sitecustomize.py) (put its folder first on `PYTHONPATH`, set `G145_EXTRA_SAVE` to the save; it gives the copy an older time stamp so the menu's Continue still loads `weye.ess`).

The script checks:
1. `@expect player.GetInCell WarehouseLock == 0`: the run starts from `weye.ess`, not from the plugin save.
2. `load x64plug`.
3. `@expect player.GetInCell WarehouseLock == 1` and `@expect player.GetItemCount 00017829 < 30` (one of the 30 arrows was fired): the plugin save really loaded.

| Build | Run | Repro.log | Exit code | Crash (from the dump, build PDB) |
|---|---|---|---|---|
| 164 base | V#11750 | no verdict (crashed in `load`) | **0xC0000005** | `Oblivion64.exe+0x332d68`, `rcx=BDCA46B500000000`: `ArrowProjectile::FinishInitLoadGame+0x188` ← `TESSaveLoadGame::InitForms` ← `TESSaveLoadGame::LoadGame` ← `Script::LoadGame` (the console `load`) |
| 164 base | V#11829 | no verdict | **0xC0000005** | same |
| 164 base | V#11906 | no verdict | **0xC0000005** | same |
| 238 fix | V#11729 | PASS (3/3) | **0** | none |
| 238 fix | V#11807 | PASS (3/3) | **0** | none |
| 238 fix | V#11879 | PASS (3/3) | **0** | none |

Base fails 3/3, fix passes 3/3 on the same script. Stacks: [`stacks.txt`](stacks.txt). `rcx` is the stuck arrow's target pointer: the low half is the ID 0 the loader gives an unmapped form, the high half is the stale stack bytes the 4-byte `LoadNumericID` did not overwrite. Earlier runs agree: 164 V#11197, V#11199 crash; 238 V#11198, V#11200 load (plugin save); edited-save control 164 V#11185, V#11189 crash, 238 V#11186, V#11190 load.

Screenshot after the load on the fix: [repro_b238_V11729_afterload.png](repro_b238_V11729_afterload.png) (WarehouseLock, bow drawn as saved; the plugin's actor is gone).

## 2. Scenario with Retail parity

[`s_g145_arrow_plugin_load`](../../../../scenarios/scripts/s_g145_arrow_plugin_load.txt) idles, then types `load x64plug` and idles in WarehouseLock. It needs the plugin save staged beside `weye.ess` (same `sitecustomize` hook as above), so it is registered as `unconfirmed` in `scenarios/index.json` (a plain sweep would not find the save). Runs: `vibqa sweep --shim --weather-sync --parallel-viblivion 1 --parallel-retail 1` with the hook on `PYTHONPATH` (reports `sweep_*g145*.json` in `E:\ViblivionQA\scratch\evid_crash\`).

**Build 272.** On fix 238 the scenario loads the save fine but then crashes **at quit** with the G-146 double free (V#12103, `0xC0000374`, stack `ClearRefList` ← `~TESWorldSpace`, [`stacks.txt`](stacks.txt)): the console load plus the harness quit triggers G-146, which 238 does not fix. So I built **272** = `04cedf5` + `d5513f8` (G-145) + `424f86f` (G-146), label `scratch-g145g146-c90494c`, to show the load with a clean exit.

| Save loaded | Build | Run | Exit code | Comparison vs Retail | Shot after the load |
|---|---|---|---|---|---|
| viblivion-made `x64plug.ess` (V#11196) | Retail | R#12073 | 0 | reference | WarehouseLock, bow drawn ([R f1641](scen_retail_R12073_f1641.png)) |
| | 164 base | V#12076 | **0xC0000005** in the load | not scored | none (crashed before the shots) |
| | 238 fix | V#12103 | **0xC0000374 at quit** (G-146, not G-145) | not scored; 2/2 shots taken | same as Retail ([238 f1641](scen_b238_V12103_f1641.png)) |
| | 272 fix G-145 + G-146 | V#12121 | **0** | **CLEAN_MATCH**: headline 99.98 %, visual 99.97 %, state 100 % | same as Retail |
| Retail-made `x64plugR.ess` (R#12040) | Retail | R#12126 | 0 | reference | WarehouseLock, 3rd person ([R f1641](rsave_retail_R12126_f1641.png)) |
| | 164 base | V#12124 | **0xC0000005**, same stack `ArrowProjectile::FinishInitLoadGame+0x188` | not scored | none |
| | 272 fix | V#12125 | **0** | (run outside a sweep) | identical to Retail ([272 f1641](rsave_b272_V12125_f1641.png)) |

Retail loads both plugin-removed saves without trouble; base 164 crashes on both; the fix loads both and matches Retail. Note: R#12126 is now the newest Retail golden for this scenario (made with the Retail save); R#12073 is the one used by the sweeps above.

## 3. Standalone `Oblivion64.exe` steps

Needs any small plugin that adds an actor (or use [`build_esp.py`](../repro/build_esp.py) to write `x64ArrowTarget.esp`, which adds actor `x64ArrowTargetRef` to the test cell WarehouseLock).

1. Enable the plugin and start the game. In the console:
   ```
   player.additem 000733d9 1
   player.additem 00017829 30
   player.equipitem 000733d9
   player.equipitem 00017829
   coc WarehouseLock
   ```
2. Shoot one arrow into the plugin's actor so it sticks (with `x64ArrowTarget.esp` as the last plugin: `prid 0B000800`, `moveto player`, then step back and shoot). Save: `save x64plug`.
3. Quit, disable the plugin, start the game, and load `x64plug` (console `load x64plug`, or the Load menu).

**Bug:** the game crashes during the load (access violation). **Fixed:** the save loads; the player stands in WarehouseLock with the bow, and the plugin's actor is simply gone.

## 4. Confidence

**High.**
- Base fails 3/3 (`0xC0000005` in the load) and the fix passes 3/3 on the same `@repro` script with `@expect` lines; the scenario agrees (164 crash, 272 clean).
- Objective verdict: exit code, crash stack, `@expect`.
- Retail compared: Retail loads the same save (and a Retail-made one) without crashing; the fix build 272 matches it (CLEAN_MATCH 99.98 %, identical shot).
- Root cause proven: the dump shows `rcx` = ID 0 in the low half and stale bytes in the high half, at `FinishInitLoadGame+0x188`, exactly where the 4-byte `LoadNumericID` writes into the 8-byte pointer field.

## 5. Remaining doubts

- The save was made by viblivion 164 with the plugin. A save made by Retail with the plugin (R#12040, `x64plugR.ess`, arrow `FF0008FD` stuck in `0B000800`, checked with [`ess_arrow_check.py`](../repro/ess_arrow_check.py)) was also loaded: Retail R#12126 fine, 164 V#12124 crash, 272 V#12125 fine. So the case is not an artefact of viblivion-made saves.
- The scenario on 238 alone ends in the G-146 quit crash; a clean scenario exit needs both fixes (build 272). The PRs are independent, but whoever verifies #33 alone with a scenario will see `0xC0000374` at quit.
- No natural in-game way to give a stuck arrow a saved target ID of 0 was found without removing a plugin (NOTES: disable, leave cell, far `SetPos`, resurrect all keep a valid ID).
