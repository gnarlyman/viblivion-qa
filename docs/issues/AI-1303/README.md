**AI Play Issue.** Every character heals with a beginner's spell for good, however high the skill.

- Measured 2027-01-02 in all six careers: levels 22-40, Restoration 65, 76, 82, 84, 99, 100, magicka 112-270, gold 12,220-55,193. All six know Heal Minor Wounds (8) and Heal Major Wounds (25 a cast), and nothing better.
- The game sells Heal Greater Wounds (40, skill 50), Heal Superior Wounds (100, skill 75) and Heal Legendary Wounds (180, skill 100).
- Deaths with magicka left: `batch1_good_238` (511 to 0 against two Elytra Matrons with 250 of 250 magicka, each cast gave 23 and each blow took 25), `batch1_knight_245` (166-200 magicka unspent, AI-1083).
- Cause: `preparation`, `readiness` and `tracker` know one goal, "Learn Heal Major Wounds from Trayvond", and call it met for ever.
- Fix: ask the game data which self-heal she can cast and pay from her pool, which is well above what she knows, and who sells it. Buy it when she talks with a seller, and plan the trip otherwise.

## Seen live
Veyra `batch1_neutral_241` (2027-01-02, 11:07 MST): died twice in Arkved's Lost Halls with 250 magicka left and 20 health a cast, planned "learn Heal Superior Wounds in Bruma", got out past three Clannfears and bought it there. Not seen yet: a fight in which it is cast.
