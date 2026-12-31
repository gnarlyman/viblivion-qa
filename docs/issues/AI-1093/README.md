**Harness / QA issue (AI play).** `vanilla_new_evil_043` (Veyrala, chaotic evil, 241 health), turns 118 to 129. Ended with a death.

She murdered Bernadette Peneles in the house, as planned, walked 11 seconds through Skingrad and was stopped by a guard. The arrest menu has three answers. The fast decision model took "Resist Arrest" (0.70) over the other two (0.16 and 0.14). Two guards took all 241 health within about 40 seconds.

**What is missing**
- The menu row says only "lowers_disposition: up to 10". It names neither the fine, the gold she has, the days in jail, nor that every guard nearby attacks.
- The same model said "new plan" with 0.93 at that moment, and no plan was asked for.
- A fight that starts by an answer is not priced. A turn later the harness knew: two guards cost far more health than she had.

**What the code should be asking:** can she win the fight that this answer starts, and what do the other two answers cost? Fine, gold, jail days and the guards near her are all game data. The price of a fight exists (`prospects`).

Not started. Belongs with AI-1083.

**2026-12-31, `vanilla_new_evil_046` (Veyrala), turns 281-291, "Permanent Retirement", Leyawiin:** `attack` on Adamus Phillida walked up to him in the open and the arrest menu came up. "Resist Arrest" was chosen, with 253 health against Phillida, his bodyguard and four more guards; dead seven decisions later. The plan had said "concealed bow shot while Phillida is unarmored", with bow and Rose of Sithis ready, but the step became `attack ... tactical`, which is a walk up to him with a blow. Two gaps: the price of "Resist Arrest" is not told, and a planned shot from hiding has no action of its own (see also AI-996).
