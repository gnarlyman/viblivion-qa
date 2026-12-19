# AI-161 · Isolated quest journal updates from earned saves

_Formerly H-355._

**Harness / QA Runner and Comparator · fixed locally.** Investigators previously ignored an activation that advanced a quest without transferring anything. An unverified model retry excludes the original `L5_terra_62` trace. A new unassisted continuation `L5_terra_69` independently [inspected the painting](source.png) from the earned tower save `L5_terra_62_t00607`. Its own audited approach `t00102` (`7c4c8f40e741`) and `t00109` isolate one new entry. This is an interaction experiment and confers no qualification credit.

The sampling policy can save before a named, live activator with a clear crime flag. Require Activate, an actual quest update window, one delivered Continue click, no inventory change, no other gameplay before the next save and exactly one new entry at the head of the saved journal. A first-menu cursor adjustment can precede the click if the delivered movement and popup match. The expected form, stage and entry ordinal come from the saved change. Verify the exact addition on a fresh save and unchanged entries for that quest on omission. Replay also checks input delivery, a menu still open before the click, and gameplay at the final save. Replay telemetry alone cannot identify the menu by name.

### Verification

The [registered scenario](../../../scenarios/scripts/s_probe_journal_update_000348e0_00026059_0003151e_40_28.txt) comes from investigation `9dd2cb29a8264eaf8c2330407f6ccf5a`. Read back all twelve fresh saves. Both uses advanced quest `0003151E` from stage 35, entry 24 to 40, entry 28. Every omission retained stage 35, entry 24. Build 151 reused both pairs of Retail results.

| Action | Retail | Build 135 | Build 151 |
|---|---|---|---|
| Activate and acknowledge | [R4](retail.png), R1 | [V8](v135.png), V6 | [V12](v151.png), V10 |
| Omit both inputs | R3, R2 | V5, [V7](omit.png) | V9, V11 |

Two earlier runs remain in the record.

* `d8aacdf211094c17b20bc0be83e8cd2f` clicked at +68, before either engine displayed the menu. Retail entered menu mode at +182 and the shim at +129. [R4](early_r.png) still had the old entry on save, while [V8](early_v.png) could not save with the window open. Allow the script time to display its message before acknowledging it. Timing alone is no gameplay defect.
* `da81ef307bb44068b41380b7c6371658` had both successful positive pairs. On a separate omission V8 delivered the save key and reached the quit request, then returned `0xC0000409`. Its missing clean evidence blocked registration. The abnormal exit was not reproduced in the complete repeat. The cause remains undetermined.

Failing controls covered the missing approach, ignored quest window, extra cursor input and a late popup. Test exclusions include unconfirmed permission, another choice, changes to other entries, missing evidence, altered input and time spent in gameplay at the intended click.
