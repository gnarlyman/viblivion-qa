# ~~AI-48 — The driver was warned away from a Blood Fountain~~

_Formerly H-238._

**Harness / QA Runner. Fixed locally, build 135 (`5a9f1a0`).** The [Kvatch walkthrough](https://www.supercheats.com/guides/the-elder-scrolls-iv-oblivion/breaking-the-siege-of-kvatch) suggests using a fountain to recover after climbing the Rending Halls ramp. The old detector treated every spell with an editor ID starting with `TRAP` as dangerous.

## Archived control

In `20261215_203237_3dfe` [turn 533](fight.png) Terra had 23.4 HP. The observation listed Blood Fountain `0009D83F` as a possible trap spell 381 units away, 120 degrees to the right. The player was facing a hostile Dremora. The driver had no healing potion, did have two magicka potions and later died fighting a scamp. The warning does not establish what caused the death.

The fountain's activation script `0009D83C` casts one of four spells on the player based on level. At level 1 it selects `000B1185`, a non-hostile Restore Health effect with magnitude 10 and duration 3. The script also tests a recharge timer. This is a potential source of recovery. Reachability, readiness and actual gain require live checks.

## Checks

* The [magic catalog](../../../src/vibqa/play/magic.py) resolves unique script identifiers to complete target spells. The [script classifier](../../../src/vibqa/play/hazards.py) recognizes activations only when every listed cast targets the player with the same known beneficial recovery effect. Direct impact damage takes precedence.
* Against the same recorded observation, version 3 of the world cache returned `nearby_restoratives` with one Restore Health candidate at the same distance and no nearby hazards. Across the QA master, 43 Blood Fountains and 70 Magicka Essences matched. Only matching live references within 1,200 units can appear in the immediate list, capped at two.
* [Spell controls](../../../tests/test_play_magic.py) reject duplicate identifiers, mixed or incomplete profiles and self casts. [World controls](../../../tests/test_play_world.py) retain warnings on unresolved trap casts and exclude mismatched live objects.

In `MQ03_halls_01`, after the [second kill](after.png) on turn 262, the driver received the fountain as a Restore Health candidate 270 units away. It healed with a spell instead. Actual fountain use remains unverified. The driver can also ask for `survey restoratives` to list other loaded sources.
