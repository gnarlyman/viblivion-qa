**Classification:** Harness / AI Play issue. Not a game bug.

## What happened
Urzara (`batch1_knight_165` to `167`) went to the Gatekeeper at least three times and ran away each time.

## Cause
1. The Gatekeeper heals 18 health a second and Urzara deals about 7. Relmyna's Tears (`00013205`), a script poison, removes that healing for good. Three bottles were in the pack. `play/poisons.py` only knew poisons that cost health, so none went on the blade and the forecast said "you cannot kill it".
2. The planner reads the journal, which still says "Jayred is still willing to come fight the Gatekeeper with me". Jayred is dead. Nothing told the planner that, or that the Gatekeeper out-heals the weapon, so every new plan began with fetching Jayred.
3. The rule that keeps a character on a quest sent the planner back although the foe could not be beaten.

## Fix (for all characters)
- Poisons that take a healing ability off a kind are read from the game scripts. One goes on the weapon before the first hit, and the forecast and the "too strong" memory count it.
- `play/quest_news.py` tells the planner who in a quest is dead, which foe in it cannot be beaten yet, and which bottle changes that.
- People seen dead are remembered with the save.
- A quest with an unbeatable foe no longer holds the character.

## Evidence
Lab `lab_carry37` from `batch1_knight_167_t18162`, Urzara's own save at the gate: Gatekeeper killed in 65 s with one bottle, health 417 to 403.

## Known gap
The save reader cannot decode 447 of 2,948 actor records in that save, Jayred's among them, so a death the character did not see can still be missed.

**Verified live, 2026-12-30 13:46, `batch1_knight_169`:** first visit after the handover. The plan read "Relmyna's Tears automatically stop its regeneration. [...] Jayred is dead; do not seek him." Three attacks on `000435B7` (two ended by the time limit, the third killed it), health 445 at the end, no death.

**Live follow-up, `batch1_knight_170`:** took both keys, opened the Mania door and entered the Shivering Isles (journal: "I've entered the Shivering Isles. I should seek out Sheogorath.").
