# After a quest notice that changes everything, she goes on with the old plan

**AI play issue.** Seen live: `vanilla_new_knight_039` (t846) and `vanilla_new_knight_040` (t10â€“13), Mograsha, "Defense of Bruma".

## What happened

- 040 t11: notice "The Great Gate has opened! I must enter it at once". Martin stands 162 units away at 92% health, 7 enemies near.
- `planner.jsonl`: new plan requested at t12, reason "the journal has moved on". Such plans took 9 to 11 s in this session.
- t12: the decision model chose after 0.24 s among fights only: Storm Atronach, `sure` 0.375. The running plan was the old one ("Hold the line beside Martin until the Great Gate opens"). The gate was not among the choices.
- That fight ran 18 s of game time. t13: "Martin has been slain. All hope is now lost."

The strategy text said "Enter the Great Gate immediately when it opens" in all three plans of that session.

## How others passed the same moment

| Session | After the notice |
| :--- | :--- |
| `batch1_good_122` t24 | `travel` past enemies, then in the gate |
| `batch1_neutral_105` t130 | `go_to` the gate, `activate` |
| `batch1_knight_186` t35 | `go_to` the gate, `activate` |

Once she is through, Martin is no longer fought over.

## What is missing

The game stands still between decisions. After a notice that ends the quest the plan is for, or begins another, waiting for the new plan costs no game time. A decision on the old plan can cost the game.

Owner: `rt_play/pilot.py`.

### Third loss: `vanilla_new_knight_041` t16–19, and the exact spot

`pilot._news_to_come` was made for this gate (AI-892), but where it is used it only removes rows that begin with `FLIGHTS`. Fights stay, and so does `survey_road_escape`. In 041 she ran for the city gate of Bruma and Martin died. Waiting for the running planner job costs no game time.
