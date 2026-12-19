# AI-130 · A useful supply instruction was confined to a different goal

_Formerly H-324._

**Harness / QA Runner · fixed locally** in `walkthrough` and `walkthroughs/shared.txt`. Build 135, `field_training` from `MQ02_terra_04_t00193`.

`L5_terra_44` heard the offer of assistance twice. At decision 7 it saw [the chest still locked](early.png), checked the active guide and asked again at decision 15. The relevant [AI-43 instructions](../AI-43/README.md) belonged to a separate quest guide. Terra left without the contents.

A built-in prose guide now archives a shared supplement and its SHA-256. A requested lookup requires a unique stronger match on at least two terms. A lock hint still requires the location, exact target phrase and a lock-related term together. The primary guide wins on a direct lock match. The driver's hint and the viewer retain the actual source. The shared passage contains no directive to embark on the other quest.

`tests/test_play_shared_guidance.py` checks both queries, stale and ambiguous matches, different locations, page boundaries, explicit custom guides, unmodified primary guidance and hash tampering.

`L5_terra_46` started from the same early save. At decision 7 the shared guidance was available. After a short wait at t42 the lock was still present at t46. Once Terra moved away it saw no lock or crime warning at t60 and [opened the chest](access.png) at t61. The [equipment change](armor.png) led to `_46_t00094` (`af0656013cb5`). The earned save contains one each of `0001C6D1`, `0001C6D0`, `0001C6CF` and two `00098496` healing potions. This is evidence of access and provisions. It does not establish how many seconds the NPC needs to finish moving.
