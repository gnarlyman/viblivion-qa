# AI-175 · Scroll spell offers before selecting them

_Formerly H-369._

**Harness / QA Runner · fixed locally.** On build 135, `L5_terra_92` decision 100 chose Protect at A Warlock's Luck. The shim reported a visible tile for the [clipped offer](clipped.png). The click at (213, 436) [missed the panel](miss.png). The balance was 96 gold.

The spell shop now groups each name with its price and magicka cost. Only actual offers and controls are selectable. Use the list track to detect clipping, drag its thumb when necessary and check the row, prices, available gold and bounds again before clicking. Purchase confirmation remains a separate decision.

Terra resumed `L5_terra_92_t00369` (`49866f93eb23`) in `L5_terra_93`. It chose Protect, [scrolled it into view](shown.png), saw [the 73 gold confirmation](confirm.png) and [accepted](purchased.png). The earned save `L5_terra_93_t00021` (`e2833eda4407`) held 23 gold and nine spells, up from eight. The sole added form was `000A97A7`. This verifies acquisition only. The tests in `test_play_menu_gear.py` include clipping and changes during scrolling.
