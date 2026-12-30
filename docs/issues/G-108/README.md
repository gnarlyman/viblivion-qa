# ~~G-108 · DLC quest notices before leaving the tutorial sewers~~

**Closed 2026-12-15 · Non-Issue / Quests & Scripting · Retail parity confirmed**
[Issue tracker](../../ISSUE_TRACKER.md) · Reported 2026-12-12

**Horse Armor and Dunbarrow Cove can both appear in the Sanctum in original Oblivion.** In two paired runs, both quests stayed at stage 0 after class confirmation. They started after Baurus's farewell while the player was still underground. The report correctly describes the interruption. We found no Viblivion-specific change to the trigger.

## Why the timing differs across add-ons

Two different quests use the number 88. In `Oblivion.esm`, Baurus's class prompt (dialogue record `0001E8EA`) sets `CharacterGen` to 87 and opens the class menu. His farewell (`00022F87`) sets **`CharacterGen` to 88**. The final sewer grate script (`CGSewerExitScript`, `0000A396`) sets **`MQ01` to 88** when the player chooses **Finished – Exit Sewers**.

| Official content | Startup condition in the installed game data |
| --- | --- |
| Horse Armor and Thieves Den (Dunbarrow Cove) | `DLCHorseArmorScript` and `DLC06ThievesDenQuestScript` check for an unstarted quest, no combat and `CharacterGen >= 88`. Neither requires an exterior cell. |
| Battlehorn Castle, Frostcrag Spire, Mehrunes' Razor and Vile Lair | Also require `Player.GetInCell ImperialDungeon03 == 0`. The next interior, `ImperialSewers03`, can satisfy that check. |
| Orrery | Checks `MQ01 >= 88` and no combat, so it waits for the exit choice. |
| Shivering Isles | `SE01DoorScript` checks that `MQ01` stage 90 is done and waits for a game-day change. |
| Knights of the Nine and Spell Tomes | `ND00SCRIPT` uses cell exclusions for Pilgrimage stage 5. Spell Tomes has no quest record. |

The table summarizes the official records. The controlled test below covers the two reported notices, with Frostcrag and Orrery as negative controls. It ends in the Sanctum and makes no claim about the exact time of later outdoor notices or modded load orders.

## Paired captures

**Passed for quest startup before the exit.** Retail 1.2.0416 (build 146) and [Viblivion main `30628bd`](https://github.com/new-coke/viblivion/commit/30628bd659f600c9c8b2e403bf8643f12680f261) (build 151) ran [`s_tutorial_dlc_startup`](../../../scenarios/scripts/s_tutorial_dlc_startup.txt) twice, R#9131 vs V#9132 and R#9133 vs V#9134. Both pairs reached the same stages in `ImperialDungeon03` (The Sanctum, `00022282`).

| Checkpoint | Retail R#9131 | Viblivion V#9132 |
| --- | --- | --- |
| Confirm Knight, frame 1590 | [Class selection](retail_f01590.png) | [Class selection](vib_f01590.png) |
| After confirmation, frame 2630 | [CharacterGen 87, both DLCs 0](retail_f02630.png) | [CharacterGen 87, both DLCs 0](vib_f02630.png) |
| First notice, frame 3550 | ![Retail Horse Armor](retail_f03550.png) | ![Viblivion Horse Armor](vib_f03550.png) |
| Second notice, frame 4130 | ![Retail Dunbarrow Cove](retail_f04130.png) | ![Viblivion Dunbarrow Cove](vib_f04130.png) |
| Still in the Sanctum, frame 5631 | [Quest stages and cell](retail_f05631.png) | [Quest stages and cell](vib_f05631.png) |

At frame 5631, `CharacterGen` was 88, `MQ01` was **84**, Horse Armor was **30**, Dunbarrow Cove was **10**, and Frostcrag and Orrery were **0**. All four end saves reported The Sanctum, identical plugin order and byte-identical change-record payloads for `CharacterGen`, `MQ01` and the two triggered quests.

**Timing limitation.** At frame 3180 [Retail already showed Horse Armor](retail_f03180.png) while [Viblivion still showed gameplay](vib_f03180.png). Both showed it by frame 3350. This one flagged frame repeated in both comparisons. Each scored 98.58% overall (`PARTIAL_MATCH`), 97.26% visual, 99.85% state and 99.75% save similarity with zero discrete state failures. The parity finding concerns which milestone starts the quests.

## How to see it in game

Start a new game with Horse Armor and Thieves Den enabled. Choose a class, finish speaking with Baurus after the Emperor's death, and stay in the Sanctum out of combat. Dismiss the main quest notices and allow several seconds of gameplay between notices. Horse Armor and Dunbarrow Cove can appear before you go through the door to the sewers.

## QA replay

The [Sanctum checkpoint](sanctum.ess) comes from a new game (`NG_reference_03_t00100`, build 135, `5a9f1a0`). The scenario freezes AI and uses the console to apply the two dialogue stages, with real class selection between them. This skips the assassination and dialogue, which explains why the Emperor is visible. The scenario never sets a DLC stage or `MQ01`. A separate normal playthrough (`NG_reference_03`, turns 219, 259 and 279) also showed both notices after class selection.

Both pairs used the ten official plugins, 640×480, HDR on, Bloom off, no MSAA and weather sync off. The Viblivion manifests confirm headless 60 Hz. All four runs captured 22 of 22 requested frames. The [scenario index](index.json) stays local to this issue because the regular sweep starts from Weye. The harness ran at QA revision `f44d0b1`.

<details>
<summary>Replay from the QA repository root in PowerShell</summary>

Use the registered build ID for the target executable (151 on the verification host). This creates a temporary copy of the sandbox configuration and leaves the standard Weye save intact.

~~~powershell
@'
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
from vibqa.config import load_config

cfg = load_config()
issue = Path("docs/issues/G-108")
name = "s_tutorial_dlc_startup"
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    sc = root / "scenarios"
    (sc / "scripts").mkdir(parents=True)
    shutil.copyfile(issue / "index.json", sc / "index.json")
    shutil.copyfile(Path("scenarios/scripts") / (name + ".txt"), sc / "scripts" / (name + ".txt"))
    shutil.copytree("sandbox_config", root / "sandbox_config")
    shutil.copyfile(issue / "sanctum.ess", root / "sandbox_config/Saves/weye.ess")
    paths = {k: str(getattr(cfg, k)) for k in
             ("artifacts_root", "standins_dir", "retail_exe", "game_dir", "viblivion_repo")}
    paths["repo_root"] = tmp
    config = root / "config.toml"
    config.write_text("retail_frame_ms = 0\n" + "".join(
        f"{k} = {json.dumps(v)}\n" for k, v in paths.items()), encoding="utf-8")
    subprocess.run([sys.executable, "-m", "vibqa.cli", "--config", str(config),
                    "run-ab", name, "--build-id", "151", "--shim", "--refresh-retail"],
                   env=dict(os.environ, VIBQA_SHIM_DLL=str(cfg.shim_dll)), check=True)
'@ | .\.venv\Scripts\python.exe -
~~~

</details>

## Unofficial Oblivion DLC Patches (UODP v27) Binary `.esp` Audit (2026-12-30)

- **Classification:** **Vanilla Data Issue — Fixed by UODP (24th Release, 2016-08-13), assumed solved on modded runs.**
- **Binary `.esp` confirmation (`DLCHorseArmor - Unofficial Patch.esp`):** `SCPT 0x02000CED` (`DLCHorseArmorScript`) adds `(Player.GetInCell ImperialDungeon03 == 0)` alongside `(GetStage CharacterGen >= 88)`. Changelog also covers `DLCThievesDen` v1.0.15 and `DLCOrrery` v1.0.7.
