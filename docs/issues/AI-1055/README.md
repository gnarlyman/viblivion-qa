**AI play issue**, cause of death of `vanilla_new_good_019` (level 11, 2026-12-31 03:00 MST).

Brienne left Howling Cave with 203 health by `travel` with `past_enemies` to a chapel far away. The Necromancer `0001EC09` (84 health) came along for 260 seconds, about 1,000 units behind, and one summoned creature after the other struck: 203, 173, 147, 114, 88, 58 (decision 333, turns 15600 to 16797). Magicka stayed full at 162 and was not used to heal. The fight that followed began at 78 health against the Necromancer, a bear and a summoned creature, and was lost after two minutes.

`heels.Heels` counts blows by the same enemy only. Each summoned creature is a new reference, so the count began anew every time. To look at: blows by whatever a caster summons belong to that caster, and turning on the caster early, at 203 against 84, was the better choice.
