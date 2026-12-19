# AI-162 · Remember the remedy shelf across shop visits

_Formerly H-356._

**Harness / QA Runner · fixed locally.** Build 135, `L5_terra_62`. With 260 gold and no instant healing, Terra cycled between All items and Alchemy in Northern Goods and Trade. It revisited the same two sellers, left for the farm and died. The shopping loop is a harness memory problem. This does not establish that a potion would have prevented death.

[All items](all.png) and [empty Alchemy tab](empty.png) at frames 1404 and 1405 identify the merchant, side, tab and budget. Replay through `L5_terra_62_t01937`, including its ancestry, recalls four fruitless visits to two merchants and a previous 159 gold offer at Anvil Mages Guild.

Use matching speaker, cell and merchant-side inventory to retain weak negative evidence from a checked tab or visible drinks. Rank merchants with a seen remedy ahead of untried sellers and those checked without success. Offer an affordable historical alternative during planning. Recheck inventory and price in person. A player inventory, an unrelated tab, an unobserved seller or an unaffordable quote does not qualify. The tests in `test_play_opportunities.py` exercise these controls and a later positive sighting.

### Live retests

`L5_terra_73` restarted at `L5_terra_62_t01580`. The quote was visible at decision 17. Terra tried local shops first and [found an offer for 163 gold](purchase.png) at the Chorrol Mages Guild. `L5_terra_73_t00420` (`a9542af327ba`) confirms 260 → 97 gold and zero → one healing potion.

It still spent decisions 4–14 cycling through empty categories at the first shop. The next pilot, `L5_terra_75`, saw an explicit empty category and immediately selected Exit at decisions 4, 7 and 11, but reopened barter twice. Keep a brief reminder in the same seller's dialogue after the tab closes. Require a matching cell, speaker, Barter and Goodbye. Suppress it on other conversations and after a remedy sighting. Live improvement with the dialogue reminder remains unmeasured.
