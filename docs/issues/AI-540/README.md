# AI-540: She paged through a shop with nothing to sell

**AI Play / Menus** · fixed in code and tests

The step "sell" of Sonnet's plan opened every page of Borba's list although she carried nothing she would sell: 40 clicks, twice
(`rt_shara_04`, `rt_shara_05`).

Fixed: with nothing for sale, or only what this merchant has refused before, `sell` says so at once. The step is settled then.

Test: `test_with_nothing_to_sell_she_does_not_page_through_the_shop`.
