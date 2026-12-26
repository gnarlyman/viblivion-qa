# AI-605: Repair hammers from one woman only

**AI Play** · fixed · seen in `rt_shara_16`, 560 to 860 s

Every card said to buy repair hammers from Sabine Laul in Chorrol. She had no business that morning and walked about the town. Shara waited 15 hours, spoke to her three times, and got none. Rasheda's shop, which always has twenty, was open all the time.

**Cause:** the name was written into the harness.

**Fix:** the game's data says who always has hammers in stock: 34 merchants. The card names the nearest who sells at this hour. Somebody who has just offered no business is passed over for three hours. She buys hammers from any of them now, not only from two.

Test: `tests/test_play_shop.py` (`test_hammers_are_bought_where_somebody_sells_them_now`).
