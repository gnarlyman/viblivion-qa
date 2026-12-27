# AI-777: Stood before the mage and could not buy a spell

**Type:** AI Play / rt-play trade. **Status:** fixed and seen in a run (`spell_lab_1`). PR [#71](https://github.com/gnarlyman/viblivion-qa/pull/71). Found by the user on 2026-12-26: `batch1_knight_007` stopped.

**Seen:** Urzara needed Heal Major Wounds and Protect for Kvatch and stood before Trayvond in the Mages Guild of Cheydinhal. The plan said "buy Heal Major Wounds". Five times she asked him about everything, was offered "Buy spells", and said goodbye. The run ended as stalled, and the career began again from the last save.

**Cause:** `buy` in `rt-play` is done inside a talk (`ask`), and that opened only the trade in goods and the repairs. The step then failed with "they did not trade", and the next plan said the same. Every new character is told to get these two spells. The way by hand did work: `batch1_neutral_013` bought Heal Major Wounds with single clicks.

**Fix, for every character:**

- A talk with somebody who offers "Buy spells" buys the spells that the plan names, as far as the gold goes, after the sale of goods (`market.learn`, `talk._business`).
- `buy` with the name of a spell also works in an open list of spells, for every driver.
- She goes to the one near her who teaches that spell, not to any merchant. A spell she knows is not looked for.
- If it is too dear or not taught there, the plan is told so, with the price.
- A thing bought under another spelling ("repair hammers") counts as bought.

**Checked:** `spell_lab_1`, build 385, from the save where she had been stuck (`batch1_knight_007_t07368`). The first talk taught her both spells, and the plan went on with its next step.

**Tests:** `tests/test_play_market.py`, `tests/test_play_talk.py`, `tests/test_play_shop.py`, `tests/test_rt_play_life.py`.
