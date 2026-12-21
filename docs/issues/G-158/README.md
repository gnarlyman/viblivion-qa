# G-158 · `showracemenu` crashes in `BSFaceGenManager::MergeFaceGenCoord`

**Game Issue (`viblivion`) / UI / Character creation** · Open · needs a standalone repro · found 2026-12-20 by dump triage

## Evidence

- Build 300 `main-07854d1` was launched by hand six times on 2026-12-17 (21:25-21:32) in sandbox
  `E:\ViblivionQA\sandboxes\eye_mod_test`. It has no DB row and no notes. Plugins were vanilla.
- **Five crashes** at `BSFaceGenManager::MergeFaceGenCoord+0x100` (BSFaceGenManager.cpp:1861), rva `0x235160`.
  - The game read a null pointer at offset `0x4f8`.
  - Stack ([`stack.txt`](stack.txt), all five in [`stack_all.txt`](stack_all.txt)): `Script::ShowRaceMenu` (TESScriptFunctions.cpp:6008)
    → `RaceSexMenu::Create+0x201` (RaceSexMenu.cpp:2513) → `MergeFaceGenCoord`.
- **One crash** at `PlayerCharacter::ComputeSkillAdvancesInChargen+0xa3`, rva `0x39b4f3`, during character creation in the same sandbox.
- Dumps: `E:\ViblivionQA\dumps\Oblivion64.exe.{16052,26232,21960,18788,11852,27436}.dmp`.
- Unknown: whether an eye mod's loose files were present (the sandbox name suggests one).

## Next

Repro on current `main`: load a save, run `showracemenu` from the console, change race and eyes, close the menu.
Do it with and without the sandbox's extra Data files.

## Repro attempt · 2026-12-20

- **Not reproduced in 8 runs** (0 crashes). Builds: 337 `g56-main-515fed2` (= current `origin/main` `515fed2`) and 300 `main-07854d1` (the build that crashed by hand).
- Scenario: [`s_g158_racemenu_repeat`](../../../scenarios/scripts/s_g158_racemenu_repeat.txt) (from weye.ess: three cycles of console `showracemenu`, change race, change eyes, Done, Yes; screenshots show the race change and a clean return to gameplay). Runs, all exit 0: V#13528, 13530, 13533, 13541 (337); V#13531, 13535, 13542, 13546 (300). The scenario has only a scratch DB row (`unconfirmed`) and no `index.json` entry.
- `s_console_menu_race` and `s_facegen_racemenu_chargen` also passed on build 300 earlier (V#12479, V#12453).
- **Sandbox diff:** `eye_mod_test\Data` matches a normal harness sandbox: junctions to the Steam install, and `Textures\` holds only the `Effects` and `Maps` junctions. No loose eye or facegen files were present. Plugins.txt matches too. So the "eye mod" theory has no support.
- **Real difference:** its `Oblivion.ini` has `SStartingCell=TestingHall` (the harness ini has it empty). The hand runs probably started in the debug cell with no loaded save and no chargen, then ran `showracemenu`. Harness runs always start from weye.ess, so they do not cover that path.
- Tried `--ini General:SStartingCell=TestingHall` (V#13476, V#13569): the harness never sees "in world" there, so the scripted input and `sHarnessConsole` never fire (timeout). Not testable with the shim as is.
- Verdict: **not reproduced from a loaded save; the TestingHall start path is unverified.** Next: hand-run `Oblivion64.exe` with `SStartingCell=TestingHall`, open the console, run `showracemenu`.
