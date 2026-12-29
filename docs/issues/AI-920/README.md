**Classification:** AI Play issue (harness). Not a game bug.

**What happened:** In lab `inv_lab_loot7` (build #406, from node `batch1_neutral_120_t16530`) `loot` took the Focus Crystal from a Grummite Shaman. The notice "Quest updated: A Better Mousetrap" came up while the container closed. `_Search.close` waited 12 steps in front of it and gave up. `loot` ended with `menu_opened` after 2 of 5 places.

**Root cause:** notices were read only while a list was open, not while it was closing.

**Fix:** `loot._Search.close` clicks a notice away through `past`, like everywhere else (#208). Test: `test_the_notice_that_comes_as_the_list_closes_is_clicked_away_and_the_search_goes_on`.

**Verified:** `inv_lab_m_loot2`, same save: 5 of 5 places searched, two quest notices clicked away.
