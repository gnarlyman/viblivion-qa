# AI-244 · Remember earlier persuasion prices for the same person

_Formerly H-439._

**Harness / QA Runner, build 135.** After a conversation, the driver could remember a repeated answer and a verified change in disposition. The earlier price of trying another approach disappeared. The player carried 23 gold, with no healing potion.

* In `L5_terra_131` at decision 81, [Orgnolf](orgnolf.png) had disposition 58 with free persuasion maxed. The offer was 17 gold for six points.
* At decision 113, [Chanel](chanel.png) showed disposition 56, another free round and an offer of ten points for 14 gold.

Keep the last valid named offer under the exact speaker reference on the played branch. Recheck the speaker identity, menu, display and positive values. Include the price and displayed bonus in the history on a repeated topic or a unique previous meeting. A previous balance, success or current offer cannot be inferred. Before spending, check current terms, stock and gold. The model decides whether to negotiate at all.

Replayed the relevant turns of `130`, `131`, `132`, `135` and `136` through `L5_terra_136_t00470` and the next search. The two entries recovered their respective prices. Orok had no remaining repeated answer after giving a new account. Both missing-history expectations failed on the old behavior. `tests/test_play_curiosity.py` checks identity, malformed offers, stale purse values, invalid menus, updates and a partial-name search.
