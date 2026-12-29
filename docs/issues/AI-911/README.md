# {ID}: Enchanted weapons stay empty: no souls bought, and Azura's Star is given to Martin

**Domain:** AI Play (inventory, all characters and drivers)

## What was wrong
- Elara, Urzara and Veyra (levels 20 to 33, 14,000 to 28,000 gold) fought with weapons that had 10 to 44 charge left. A filled soul gem was used when one was in the pack (AI-898), but nobody ever bought one or was told how to get one.
- All three did the quest *Azura*, and all three handed Azura's Star to Martin in *Blood of the Daedra*, where it is lost for good. The quest guide itself sent them there for it.

## What it does now
- **Buying:** when the weapon she fights with, or a good staff, is at a quarter or less and no soul is in the pack, a visit to a merchant who may have filled gems also buys souls. The cheapest charge comes first, no soul is greater than what is missing, and at most a tenth of the purse goes into it per shop. The next quiet moment uses them.
- **Telling them apart:** an empty and a filled Grand Soul Gem have the same name in the shop. The price gives it away: a shop has one markup, and what a gem is worth depends on its soul. When two readings are possible, the gem is not bought.
- **Advice:** the planner reads `to_fill_it` beside the charge: who sells filled gems, and the next step toward Azura's Star when that quest is not over.
- **Martin:** the guide says to bring him another artifact, and names shrines that ask for little.

## Seen in the game
`labgem_2` (build 406, from `batch1_neutral_118_t13397`): ten gems at Calindil's for 2,059 gold, every one filled. The Daedric Dagger of Frost went from 10 to 3,010 of 3,150.

## Still open
- The Star of these three characters is gone. The advice about it can only help characters who have not finished the quest.
- Soul Trap, to fill gems and the Star in a fight, is not used yet.
