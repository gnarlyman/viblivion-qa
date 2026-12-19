# AI-212 · Carried spell scrolls were missing from trade searches

_Formerly H-406._

**Harness / QA Runner, build 135.** `L5_terra_121` reported four possible spare items in `consult trade`. The [inventory](inventory.png) also shows Chameleon and Flash Bolt with values 58 and 26. Both were in the live carried array. The two BOOK records (`00084AEB` and `000888BF`) have zero stored base values. The displayed inventory figures are not guaranteed shop prices.

Identify spell scrolls by the scroll flag, absence of a skill or script, and a resolved scroll enchantment with effects. Show them after priced equipment as consumables with unknown value. Match possible book merchants separately from spell vendors. The booksellers Phintias, Mach-Na and Bugak gro-Bol share service bit 3. The updated world index and survey support `book merchant`.

Replaying the first inventory yielded the same four spare gear rows plus both scrolls and a mapped bookseller lead in Leyawiin. A real offer and actual transfer remain unverified. Tests exclude books, letters, scripts, duplicate records or inventory stacks, missing links, missing enchantments and equipped items. The service query initially returned nothing. Both cold and cached index lookups now distinguish the book provider from other trades.
