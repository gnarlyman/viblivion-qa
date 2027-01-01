**Domain:** Harness / AI play, all characters. Found in `batch1_neutral_211`, decision 419, while following session 210's eighteen searches for "Tamika Vintage 399".

**What happened.** Veyra looked for two rare wines for "Alchemy Training" over two sessions, found both in Frostcrag Spire, and brought them to Sinderion. `ask` opens a merchant's shop too and sells what she has no use for. It sold both wines to Sinderion for 38 gold together with crab meat, corn and garlic. Only then was training asked for, and the answer was: "They have another answer for whoever carries this. It is not in your pack."

**Not the first time.** In 120 recent sessions: Surilie Brothers Vintage 399 in `batch1_neutral_210` (605), `batch1_neutral_211` (353, 419) and `batch1_knight_197` (740), Tamika Vintage 399 in `batch1_good_209` (638) and `batch1_neutral_211` (419). Other goods that some quest takes were sold six more times (Elven Bow, Flawless Pearl, Ectoplasm and so on). Whether their quests were open then was not checked.

**Cause.** What a quest needs was kept in two cases only: the game marks the thing as a quest item, or the journal names it. 91 ordinary things are neither, and somebody in the game takes them for a quest: wines, 20 bear pelts, 5 flawless pearls, grand soul gems, matrices, the oddities for the museum.

**Fix.** The talk data tell who takes what for which quest at which stage (`Gates.takes`). The pack asks that now: such a thing is neither sold nor dropped while its quest is open at that stage.

**Open.** Things picked up before the quest asks for them are still sold.
