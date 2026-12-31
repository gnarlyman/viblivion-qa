**Class:** AI play issue (choice of weapon). Not a game bug.

### What happened
`vanilla_new_knight_019` (Mograsha, level 11) died at 10:59:34 UTC on the way to Anvil. At 10:55 they met one Bandit Carrier with a Club in hand (base damage 7). In the pack was a Longsword of Sapping that "strikes harder by 283%". After 49 s they had lost 158 of 293 health and the bandit 31 of 121. Then they fled, and died after more than two minutes of running.

### Cause
1. **The fight.** With one major gain left, `chores.spares_the_level` keeps the lesser weapon, so that a Blade rank does not end the level early. A practice fight with a lesser weapon is watched (`practice_over`) and finished with the best one when it costs too much. A fight to spare the level was not watched. Also, `ready_weapon` would have chosen the club again right after such a switch.
2. **The flight.** 126 of 126 magicka the whole way, and no healing spell, only potions. That is AI-1055, fixed by #351. This session was older than the fix.

### Fix (for 1)
- `chores.watch_cost`: every fight with the lesser weapon is watched, whatever the reason for it.
- When it costs too much, the fight goes on with the best weapon (`ready_weapon(earnest=True)`), and that kind of foe gets the best weapon at once from then on.

On the recorded fight the switch comes after 7 s, with 237 of 293 health left.

### Still to see
A fight with the lesser weapon that changes to the best one, in a live career.
