# AI-190 · Separate training cost from a projected healing reserve

_Formerly H-384._

**Harness / QA Runner · fixed locally.** In `L5_terra_109` decision 30 on build 135, the player had [65 gold after barter](../AI-185/sold.png), confirmed by `t00097` (`64ff29f018db`). The cheapest known minor lesson was estimated at 60. A prior healing quote of 159 made the joint shortfall 154. No lesson appeared in the returned choices, so its location and the remaining five gold were hidden.

Keep the original choices that preserve the full reserve. When none fit and the cheapest known lesson alone fits, expose that one separately with the after-spend balance, location or living trainer and a warning about the reserve. The quote is historical, availability and actual prices still require checking. This is an estimate. No purchases, allocation or training happen through the query.

`test_play_opportunities.py` first failed for the missing alternative. It checks a local teacher, a 65-gold purse with a 60-gold mapped lesson, an empty purse, missing inventory coverage and adequate funds for both. The 100-gold historical quote in the synthetic control differs intentionally from the real one.
