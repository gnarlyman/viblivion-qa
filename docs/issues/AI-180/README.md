# AI-180 · Find carried scrolls by effect

_Formerly H-374._

**Harness / QA Runner · fixed locally.** In `L5_terra_92` on build 135, decision 344 accepted Bravil Recommendation. [Kud-Ei's receipt](issued.png) showed Beguile added. On the continuation `L5_terra_99` from `L5_terra_92_t02248`, decisions 18 and 24 searched the inventory for "charm" and "scroll". Both returned zero matches with complete coverage. The live possessions actually held one `000150B9` [beside Varon](varon.png).

Read the scroll flag on BOOK, follow ENAM to the exact scroll ENCH record and use the effect catalog. Keep the reference separate from the names of learned spells. The catalog describes the item. Whether a cast hit or changed disposition needs fresh evidence.

Replaying decision 24 now returns Beguile for "charm" with Charm 30 on target for 20 seconds. "scrolls" also returns Chameleon and Flash Bolt. `test_scroll_effect_lookup_uses_the_carried_book_link_not_a_same_named_spell` originally identified a book. Controls include a spell with the same name and ordinary reading material.

**Live retest.** On the same checkpoint, `L5_terra_102` decision 14 searched for charm. The pilot [selected the scroll](selected.png) and [cast toward Varon](cast.png) at decision 18. The complete stack count went from one to zero. On the next check his visible disposition was still 54. A spent scroll alone cannot establish whether it hit or applied an effect. The earlier result omitted the debit. Replay now reports a single consumed scroll and explicitly leaves hit and effect unconfirmed. Missing, partial, duplicate or mixed stack evidence produces no such claim.

At decision 28, a bribe raised the score to 64. [The next offer](hover.png) was 17 gold for seven points. Its enabled button background had become transparent on hover. Recovered the visible quote through the matching text child of the enabled target. Disabled controls still fail closed. The same approach also covers the Done button. No claim that the quest advanced.
