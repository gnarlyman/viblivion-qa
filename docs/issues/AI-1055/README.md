**AI play issue**, cause of death of `vanilla_new_good_019` (level 11, 2026-12-31 03:00 MST).

Brienne left Howling Cave with 203 health by `travel` with `past_enemies` to a chapel far away. The Necromancer `0001EC09` (84 health) came along for 260 seconds, about 1,000 units behind, and one summoned creature after the other struck: 203, 173, 147, 114, 88, 58 (decision 333, turns 15600 to 16797). Magicka stayed full at 162 and was not used to heal. The fight that followed began at 78 health against the Necromancer, a bear and a summoned creature, and was lost after two minutes.

`heels.Heels` counts blows by the same enemy only. Each summoned creature is a new reference, so the count began anew every time. To look at: blows by whatever a caster summons belong to that caster, and turning on the caster early, at 203 against 84, was the better choice.

**Correction (2026-12-31):** the creatures that struck Brienne on the way were for the most part wild animals (a wolf, a bear and others), not summoned ones. Only the creatures with 175 health look summoned. The main cause was another one: the heal spell was ready and magicka was full at 162 for the whole run, but `care.heals_on_the_go` never casts with an enemy within 1,200 units. On a run past enemies that is now allowed. Still open: `heels.Heels` counts the blows of one enemy only, so a run that many different ones make costly is not ended.

### Seen again, 2026-12-31
`vanilla_new_knight_019` (Mograsha) died at 10:59:34 UTC in the same way: more than two minutes of running past enemies with full magicka (126), and only potions for healing. The session was older than #351. `vanilla_new_knight_020` runs with the fix.

### Seen live, 2026-12-31
`batch1_good_193` (Elara), decisions 287 onwards, Fort Bulwark: on a run past a conjurer and two summoned atronachs the heal was cast again and again (magicka 260 to 213), and health rose from 320 to 436. The healing part works.

Still open: `heels.Heels` counts the blows of one enemy only. A run that several enemies make costly together is not ended.
