# AI-87 · A busy host interrupted a paired investigation after its first sweep

_Formerly H-281._

**Harness / QA Runner. Fixed locally.** The Skingrad Fighters Guild entry from `L5_terra_11_t01328` on build 135 passed the initial sweep. Four other runs started before the build 151 sweep could be admitted. The investigation stopped after registering its comparison build in the trial database. Starting again previously meant rediscovering the interaction and repeating eight successful captures.

[Resume a comparison](../../../src/vibqa/play/investigation.py) with the same sessions and builds, adding `--resume-comparison` and the 32-character investigation ID. This only applies when the first sweep completed and no second sweep has started. The command rediscovers the original interaction, checks staged inputs, settings, build identities and the initial verification, and requires all four Retail captures to remain reusable. Host admission still applies. Explicit `--promote` requires successful verification on both builds.

[Tests](../../../tests/test_play_investigation.py) check pin loss, modified data, partial trials and promotion. New paired requests retain the intended comparison executable hash. The interrupted trial predates that field. Its comparison registration identifies the build ID, revision and executable path. It lacks a historical hash of that executable. The initial build has its recorded hash.

### Successful resume

`17fbf452fa514d63b5e964044fd338d6` resumed once the host was free. Build 151 used the four original Retail runs with zero fallbacks. A persistent file with an OS lock excludes simultaneous resumes and releases on process exit. The private database has two completed batches and twelve successful, clean captures. All eight Viblivion runs were headless, HDR enabled, Bloom off and multisampling 0.

| Test | Retail | Build 135 | Build 151 |
| --- | --- | --- | --- |
| Activate door | R#4, R#2 | [V#6](4_6.png), V#8 | [V#11](4_11.png), V#10 |
| Omit input | R#1, R#3 | [V#7](1_7.png), V#5 | [V#12](1_12.png), V#9 |

Every use reached `00027D58` and every omission stayed outside. All state comparisons scored 100%. The 96.61% visual score for entry did not indicate a failed transition. The investigator promoted [s_probe_cell_0002db89_00027d58](../../../scenarios/scripts/s_probe_cell_0002db89_00027d58.txt) with [the original save](../../../scenarios/fixtures/5d3e55c57cafec7511d2235a8c40db71ab7d59d8269882d0c5d8dd825b494d2f.ess). The scenario stops well before sleeping or leveling.
