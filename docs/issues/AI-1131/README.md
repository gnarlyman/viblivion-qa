# In a fight: one small heal after the other, and a blow taken for each, with the enemy nearly dead

**Kind:** AI Play Issue (fight layer). Belongs to the fight layer plan, like AI-1082, AI-1083 and AI-1115. Not fixed.

## What happened
`vanilla_new_evil_051` (Veyrala), step 615, 2027-01-01 00:48â€“00:49 UTC, alone against a Daedroth near an Oblivion Gate (`duel_trace.jsonl`, `FF003E7F`, seq 14254â€“14701). Start: 277 health against 280.

- Up to seq 14499 the fight was even: Daedroth 40.2, Veyrala 60.5, with 90 magicka.
- From then on, for 200 ticks, no blow was struck. Seven heals in a row. The first two gave about 28 health each. The next five were begun with 10â€“22 magicka and gave about 12 each.
- In the same time the Daedroth landed four or five blows of 14â€“34 each. Fatigue was full again (296), so she could have struck hard.
- It ended at 45 health by `timeout`, the Daedroth still at 40.2. Two decisions later Veyrala was dead.

## Why
- `finish_now` in `play/duel.py` asks for 30 health or less, or three average strikes. 40.2 was just above both.
- `mend_ready` asks for the magicka of one heal (8.7 by then, as the last cast had cost), not for what that heal gives against what the enemy takes in the same time.
- `MEND_RACE` ("heals cannot keep up: strike instead") is the right question, but it is off by default, and only looks at recoil windows.

## Proposal
One question for every tick: does healing get her further than striking? Heal given per cast and health lost per cast are both measured in the same fight already. When a cast costs more than it gives, strike or leave; when the enemy needs fewer blows than she can still take, finish it. To be judged on the recorded fights before it is turned on.
