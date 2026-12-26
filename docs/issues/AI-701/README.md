# AI-701: A worn thing without a price ended the session

**AI Play / Harness** · fixed in code and tests · found on 2026-12-26 in `rt_life_43`

`TypeError: sequence item 0: expected str instance, NoneType found` in `preparation.do_now`, 351 seconds into the session.

**Cause:** the list of what a smith should mend takes names from the price list. The Bands of the Chosen are not in it, so the name was empty.

**Fix:** a thing without a price is left out of the list.

Test: `tests/test_play_shop.py`.
