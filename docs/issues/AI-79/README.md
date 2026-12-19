# AI-79 · Discovery rejected earned continuations

_Formerly H-272._

**Harness / QA Runner. Fixed locally.** The initial discovery pass rejected `L5_terra_01` through `L5_terra_09` at the fresh New Game identity check. An earned continuation starts in its parent's saved cell. A fresh run starts at the title screen. The two need different checks.

[Continuation audit](../../../src/vibqa/play/continuation_audit.py) verifies the parent branch, the actual starting save, matching goal and build, physical actions, model decisions, remaining turns after the candidate checkpoint, and the independent verdict. [Discovery](../../../src/vibqa/play/discovery.py) counts sibling branches as one title start. The tutorial breadcrumb auditor still requires a fresh title start. [Controls](../../../tests/test_play_discovery_continuation.py) cover stale or mismatched goals, bad receipts, steering after the selected save and marker input. `MG_brew_01` and `MQ03_guild_01` passed the resumed audit but had no eligible activation. `L5_terra_07` and `L5_terra_08` have outdated goal definitions and recorded operator stops, so they remain excluded.

Build 135, `L5_shop_sample_01` from `L5_terra_09_t00076`. The model made 21 decisions in 145 seconds with cost unreported. The command used `--sample-interactions` to save when the intended reference was under the crosshair after a quiet approach. The model chose to [speak with Felen Relas](dialogue.png) on the next turn. It also [bought two potions](purchase.png) on turn 42, paying 318 gold and retaining 84. Its selected attributes differed from `L5_terra_10`. The decision limit ended this short experiment at level 1. Sandbox removal was confirmed.

`play investigate --build-id 135 --compare-build-id 151 --discover-only L5_shop_sample_01` returned one eligible dialogue case. `L5_shop_sample_01_t00025` (`f7bf1aa632af`) preceded activation on turn 27. The candidate checks who answers. It does not replay a transaction. [Investigation procedure](../../AI_PLAY_INVESTIGATION.md).

### Confirmed sweep scenario

On December 16, 2026 the same investigation with `--promote` added [s_probe_dialogue_0002d06c_0002d068](../../../scenarios/scripts/s_probe_dialogue_0002d06c_0002d068.txt) and the [earned fixture](../../../scenarios/fixtures/f7bf1aa632afde666dfb2cb2a5d489e97951a5fe86b16520ad8332a542c5688f.ess). The stored bytes match the source save hash. Felen Relas answered on both attempts in each engine and neither omission produced dialogue. The second comparison reused the same four Retail captures.

| Input | Retail | Build 135, `5a9f1a0` | Build 151, `30628bd` |
| --- | --- | --- | --- |
| Activate | R#2, R#3 | [V#8](2_8.png), V#6 | [V#11](2_11.png), V#10 |
| Omit activation | R#1, R#4 | [V#5](1_5.png), V#7 | [V#12](1_12.png), V#9 |

Run IDs are local to `E:\ViblivionQA\ai_investigations\ca0a1beda9ef4b9a883eccba57f7ba06`. See `investigation.json`, `sweep.json` and `comparison.json`. All 12 captures recorded a clean host and succeeded. Both batches finished. All eight port captures had headless mode active. All twelve renderer records had HDR enabled, Bloom off and multisampling zero. The holdout here is omitted input. Transaction price, potion transfer and training effects remain outside the dialogue check.
