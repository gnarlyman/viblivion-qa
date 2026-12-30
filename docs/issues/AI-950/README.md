**Harness issue (AI play).** Classification: missing game rule in the advice, not a game bug.

## What happened
`batch1_knight_134`, 2026-12-30: Urzara caught **Astral Vapors** (disease: stunted magicka, weakness to magic) and had 20 of 200 magicka. For more than 2,000 turns (t4964 to t7310) the session went between the chapels of Chorrol and Skingrad.

- The Altar of the Nine answered "Repent your crimes, wicked one!" each time. All harness advice still said to pray, or to wait until after midnight and pray again.
- "Wait 1 hour to refill HP & MP" was offered again and again and gave `no_gain`. With stunted magicka nothing comes back by waiting.
- It ended when the model ate a Mandrake Root by name (AI-947) at t7310. The disease was gone and magicka came back.

## The game's rules
- Script `AltaroftheNine` (00066CD8): it refuses when the player has a bounty, or when infamy is higher than fame. Time does not change that.
- `Actor::UpdateMagicka` uses `STUNTED_MAGICKA`: no return while it is active.
- `MagicCaster` stops after the first effect of an eaten ingredient (`WORTCRAFT`). So an ingredient whose first effect is Cure Disease is a cure and does nothing else: Mandrake Root, Clannfear Claws, Root Pulp, Shepherd's Pie.

## Plan
1. One function in `care.py` says whether the altar will bless. A refusal is remembered until a quest is finished or the altar blesses. All advice to pray asks it.
2. `drink` with "Cure Disease" also finds an ingredient whose first effect is that cure.
3. No offer to wait for magicka while magicka is stunted.

## Fixed in #247 (`fb1b4e83`)
The altar's refusal is remembered until a quest is finished; all advice then names another cure. `drink` "Cure Disease" also eats an ingredient whose first effect is the cure. No offer to wait for stunted magicka. Checked by replaying the recorded session. The raw behaviour (a Mandrake Root cures) was seen live at t7310.

## Seen live
`batch1_knight_135/136`: the altar refused at t341, `gather` Mandrake Root was offered at t345. Urzara bought one at The Main Ingredient, `drink` "Cure Disease" ate it at t549 of the next session, and magicka came back. About 750 steps from refusal to cure, before 2,300.
