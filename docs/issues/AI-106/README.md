# AI-106 · Avoid optional touch spells in a crowd

_Formerly H-300._

**Harness / QA Runner. Fixed locally.** During automatic recovery `20261216_033953_7a20` from `L5_terra_32_t00504` on build 135, Terra retreated into an occupied inn. At decision 33, physical turn 163, [Storn was targeted](before.png) at distance 40. [After Cold Touch](after.png), his HP stayed at 24.1 while MP fell from 80 to 54.754. Living, non-hostile `00035725` closed from distance 152 to 88 and lost six HP, 62 to 56. [Anvil Guard](guard.png) interrupted recovery with a 40-gold bounty at decision 36. The character had 15 gold, accepted jail and served the sentence. The timing suggests accidental friendly fire. These observations cannot attribute damage or the bounty conclusively.

[Attack execution](../../../src/vibqa/play/skills.py) now checks moving bystanders before a discretionary cast. It considers a close step beyond and beside the pick, excludes separate floors, and tells the model when it skipped a cast. No pass is made at changing legal status, deciding who to engage or changing quest logic. This does not guarantee a safe melee action or predict actor motion.

Replaying the pre-input sample through `skills.attack` without advancing the game now withholds the cast. Removing `00035725` or `0000BC7B` alone still withholds it. Removing both restores it. The [combat controls](../../../tests/test_play_combat_magic.py) failed before the change and pass with friendly, unknown, dead, hostile, offset, separate-floor and distance cases. Effect on arrest rates is unmeasured. No game defect claimed.
