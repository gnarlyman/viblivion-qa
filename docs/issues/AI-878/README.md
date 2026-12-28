# Eight seconds behind the shield with three enemies in reach, one of them nearly dead

**Classification:** AI Play Issue / fight controller (`play/duel.py`). Not a game issue. Seen on build 399. Rare, no proven fix.

## What happened
`batch1_good_093` (Elara), decision 99, near Gottlesfont Priory: two Goblin Warlords (about 935 health each) and a third enemy (330) that joined. The fight lasted three and a half minutes. From step 4790 to 4862, 8 seconds, she only blocked: 237 to 56 health, with full magicka and fatigue. She died half a minute later.

The Warlord in front of her stood 57 to 77 units off with 16 to 29 health. Her last eight landed blows took 53 to 92. Three units of its health went by the shield alone.

## Cause
With three enemies taking turns, one of them is always in the middle of a blow. "A blow is coming, so block" never let go. A shield covers only the front.

## Measured
74 sessions (`_070` and later), health lost and dealt per second in a duel, by enemies within 170 units:

| In reach | Blocking: lost / dealt | Striking: lost / dealt |
|---|---|---|
| 1 | 5.6 / 5.6 | 4.2 / 15.4 |
| 2 | 7.4 / 4.6 | 5.0 / 19.6 |
| 3 | 9.3 / 5.0 | 5.6 / 18.7 |

She blocks when a blow is coming, so this is no proof that striking would be safer. Blocks of 3 seconds and more with two or more in reach: only 2 in 74 sessions, at 18 health lost per second.

## What does not help
`VIBQA_DUEL_LAST_LANDED` (off) lets one more blow end a fight when the enemy has less health than the last landed blows took. In 143 sessions she was already striking in 6,452 of the 6,748 ticks where that applies. 23 enemies were left alone for 5 ticks or more. This fight is not among the worst of them.

## Ideas, to be tried in a fight lab
- With two or more in reach, end a block after about one second, for a blow at the weakest or a way out.
- Leave earlier: at decision 98 the odds were two times 935 health against her 288.
