# PR #115 save investigation

Read back the archived `saves/qa_end.ess` from Retail and both passes on main build 322 at `66e2ce459e4acf46d136787665b2cb8a36159833` and PR build 323 at `971ad24775ba5aec0ea50b803b9e0c61d0278d68`. All 30 checkpoints parsed through the final section. The QA comparison used the Weye seed. Form and variable names below come from the local `Oblivion.esm`. The capture paths, effective settings and original gate results are in the [run ledger](runs.csv) and [save checks](save-checks.json).

| Scenario | Retail | Main first / repeat | PR first / repeat | Verdict |
|---|---:|---:|---:|---|
| `s_save_load_menus` | 5511 | 12802 / 13101 | 12803 / 13097 | Failed Hand to Hand progress parity twice. Input consumption and save/load effects unverified. |
| `s_crafting_spellmaking_enchant_sigil` | 5520 | 12824 / 13110 | 12825 / 13111 | Passed crafted content and references after ID mapping. The QA comparator reports two failures for the same ID shift. |
| `s_display_widescreen_msaa_bloom_matrix` | 5558 | 12936 / 13154 | 12937 / 13155 | Failed background quest local parity twice. Quest consequences unverified. |
| `s_oblivion_plane` | 5561 | 12948 / 13158 | 12949 / 13159 | Failed the default-weather ID check against R#5561 twice. Another Retail capture stores the PR weather ID. |
| `s_shadow_fade_check` | 6277 | 12978 / 13174 | 12979 / 13175 | The PR weather transition repeated. Main also transitioned on the repeat. A PR-only save failure was unverified. |
| `s_g105_loading_reopen` | 11966 | 13004 / 13182 | 13005 / 13183 | Failed dynamic reference count parity once. The repeat passed. All runs returned to gameplay. |

## Hand to Hand progress

**Game behavior, combat and skill progression.** R#5511 and both main runs saved `1.702223` Hand to Hand usage. Both PR runs saved `1.102223`. All five records retained Hand to Hand level 2. The other decoded skill usage values and levels matched within the comparator tolerance. The three player health, magicka and fatigue modifiers at the start of the record were all zero. The player saves landed in the Creature Testing Hall. The main and PR player coordinates differed by 0.028 units in both pairs. Both V builds were about 3.8 units from Retail in the ESS.

The master record `SKIL 00000042` has attack usage of 0.6. The saved gap equals one such increment. During hit processing the game queues skill credit. It applies that credit once the actor leaves the attack animation actions. The save comparison measures the resulting progress. It cannot count individual hits or distinguish attack initiation, contact, credit timing and quickload behavior. [Hit processing and queued credit](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/Actor.cpp#L6978-L6988) · [Application of queued credit](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/Actor.cpp#L15146-L15158)

All four shim logs contain the same 18 attack presses and releases at the same script-relative frames. All four console logs also contain the same malformed command `irsiadb` while setting up the encounters. The nine intended spawned bases were present under the same IDs. The saved mud crab `FF000901` retained a leveled inventory change only on the PR, and multiple actors show differences in saved positions or inventories. The [main](saves-evidence/12802-f07589.png) and [PR](saves-evidence/12803-f07589.png) encounter captures show the player facing the Bandit Bowman. No captured frame establishes which swing earned different credit. The raw captures archive only the final checkpoint, so the difference cannot be placed before or after the quickload from these saves.

## Crafted content

**Harness issue, QA comparator.** Both PR runs allocate all six forms one ID higher. The matched records below agree with Retail and both main runs after translating the created IDs and masking the existing three bytes of ENIT or SPIT padding. This comparison includes all created-form flags, subrecords and effect data, and resolves both weapon enchantment links. [Created-form comparison](../../../src/vibqa/compare/ess_diff.py#L2048)

| Created form | Retail and main | PR |
|---|---|---|
| ArcaneBlast spell | `FF0008FE` | `FF0008FF` |
| MageDagger enchantment | `FF0008FF` | `FF000900` |
| MageDagger weapon | `FF000900` | `FF000901` |
| ArcaneMix potion | `FF000901` | `FF000902` |
| SigilBlade weapon | `FF000902` | `FF000903` |
| SigilBlade enchantment | `FF000903` | `FF000904` |

The player base `00000007` knows ArcaneBlast under its mapped ID. Its other decoded fields agree. The player reference `00000014` has one of each created weapon and potion, the same static inventory deltas and 9,984 gold. Both weapons have matching saved change record flags, versions and value payloads under their mapped IDs. The potion creation UI shows the same four effects. The comparator currently compares created records by type and FormID and compares the player's spell list by FormID, so the shift trips both checks. The final allocator ID was `FF000904` in Retail and main V#12824 and `FF000905` in main V#13110 and both PR captures. The event that changed ID allocation and crafted item behavior after a subsequent reload remain unverified. [Main potion result](saves-evidence/12824-f05974.png) · [PR potion result](saves-evidence/12825-f05974.png)

## Ushnar's Terror script local

**Game state, quest script.** Quest `00071FE1` is Ushnar's Terror (`SE43`). Its script `00072DA3` (`SE43Script`) declares slot 1 as `BhishaNear`. During GameMode, before stage 200, the script updates this local using the distance between Ushnar and Bhisha and a 512-unit threshold. The Weye seed and both PR saves contain the same three-byte script payload `00 00 00`. Retail and main contain one numeric entry, slot 1 = 1.0, with bytes `01 00 01 00 00 00 00 00 00 00 00 00 F0 3F 00`. All five saves have flags `08000000` for script locals alone and no ScriptEffectData or player journal entry for SE43. The game omits zero-valued locals during save. The differing payloads therefore encode whether the local was set. The Weye exterior and menu replay captures neither actor's distance or script execution, and does not exercise the quest's progression. [Local serialization](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/TESShared/TESScript.cpp#L492-L532)

## Oblivion Plane default weather

**Harness comparison, Retail baseline dependence.** Current and override weather are both `00032E15` (`Obliviondefault`) at 100% in all five captures. Last weather is null. Only default weather differs among the gated sky fields. R#5561 and main saved `00067199` (`OblivionStormOblivion`). Both PR runs saved `00067198` (`OblivionElectrical`), also present in archived Retail R#3252 and R#6270 with the same current and override weather. Earlier Retail R#2143 saved a third default, `00032E15`. Sky can roll its default from the climate while rendering the active override. The gate still requires the default ID to match. The [main](saves-evidence/12948-f02835.png) and [PR](saves-evidence/12949-f02835.png) final captures show the active forced weather. Those frames do not measure what happens after removing the override. [Sky weather selection](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/TESShared/Sky/Sky.cpp#L2074-L2114) · [Earlier captures and H-85](../../issues/H-85/README.md)

## Market District weather transition

**Harness comparison, weather control.** The shadow scenario calls `fw 38eee` without the persistent-override argument, then sets the clock to 19.8722. All saved sky states had override null and default Clear `00038EEE`. R#6277 and main V#12978 retained current Clear with last weather null. Both PR saves held current Cloudy `00038EF0`, last Clear, blend 12.46%. Main repeat V#13174 held current Overcast `00038EEC`, last Clear, blend 11.22%. The three transition runs changed at script frame 965 near hour 19.87234. The earlier `fw` sync after load set Clear in all four shim timelines. Because the transitioning saves acquire a non-null previous weather, they miss the comparator's stochastic weather exemption. The final street shots cannot isolate shadow fading from pose, light and weather differences. [First main](saves-evidence/12978-f02547.png) · [First PR](saves-evidence/12979-f02547.png) · [Repeat main](saves-evidence/13174-f02547.png) · [Repeat PR](saves-evidence/13175-f02547.png)

## Loading reopen dynamic references

**Harness comparison, generated actor counts.** Retail R#11966 had 157 leveled-created creature records and nine other dynamic references. Both main runs had 158 and nine. PR V#13005 had 162 and five. The total was only one higher, but the gate exempts a leveled-creature count difference only when the other dynamic count and combat count agree and the remaining guards pass. The first PR run had four fewer other dynamic refs. These were changes in the generated NPC population. Retail, the main runs and PR repeat V#13183 each saved five new dynamic NPCs from the Bandit and Conjurer pools. V#13005 saved one new Bandit Bowman and retained four seed NPC refs. V#13183 returned to 157 leveled creatures and nine other dynamic refs, matching Retail's counts with a different selection of actors. All five saved zero combat actors. The captures show the viewport open after the third teleport. This scenario exercises conventional chained loads and leaves the fast G-105 window untested. [Comparator count guard](../../../src/vibqa/compare/ess_diff.py#L473) · [First main](saves-evidence/13004-f02378.png) · [First PR](saves-evidence/13005-f02378.png) · [Repeat PR](saves-evidence/13183-f02378.png) · [G-105](../../issues/G-105/README.md)
