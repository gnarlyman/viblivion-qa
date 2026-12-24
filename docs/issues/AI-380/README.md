# AI-380: a decision at every door

**Status: BUILT**, on branch `qa/ai-play-career`. Checked on recordings and in live games.

`nat_01` took 4,904 decisions, at about 16 seconds each, until it was ready for Kvatch. 1,990 of them (41 percent) went into
getting somewhere:

| Action | Decisions |
|---|---|
| `travel` | 666, of which 190 ended early by the timer (gone since [AI-368](../../AI_PLAY_NAVIGATION.md)) |
| `activate` | 584, of which 459 on doors |
| `survey` | 375, of which 197 were followed by walking to the first result |
| `go_to` | 365 |

## What changed

One request goes the whole way (`play/onward.py`). After a walk to a door she goes through it, looks her destination up again
on the other side and walks on, until she is there. A notice with nothing to choose ("Door opened with Iron Key.") is
acknowledged, and she gets its text (`just_read`).

Every step is an ordinary turn, with the same checks and saves. Only the question to the model is left out. It is asked as soon
as something is not as expected: the door is locked or a crime to open, the way leads back, an enemy comes, she was hurt, her
health or magicka is below half, the quest moved on, or she is going in circles.

`travel` also takes a name (`{"query": "Rasheda"}`) and looks it up itself. If only one result carries that name she goes there,
otherwise she sees the results and chooses. In 300 recorded lookups that were followed by walking to a result, she always took the
only one that fit, and with two of the same name sometimes the second. A person in another town is one request too: out of the
building, over the map, and in at the door. The goal texts name the person or place now, not the steps.

Two more cases count as settled since `onward_try_007`. If one thing of that name is here and the others are elsewhere, the one
here is meant: there are eight Altars of the Nine. In the recordings she then took it 364 times of 453, and most of the others
were about one book in a locked case. And if nothing bears the name she gave, a longer name will do: Great Chapel of Stendarr
for the Chapel of Stendarr, 139 of 155.

After a walk to something with `go_to`, measured over the 40 sessions of the three careers:

| She stands at | What she did next | Now by herself |
|---|---|---|
| A shut gate or door inside a dungeon | Opened it 11 times. The others were a crime warning, a gate that stood open, and one repair | Yes, if the game says that it is shut |
| An altar, a painting, a tomb | Used it, 5 of 5 | Yes |
| A person | Spoke to them, 24 of 29 | `ask`, if they are alive, awake, no enemy, and were not asked in the last three hours |
| Nothing yet: the goal is on another floor | Took the door that the answer named, 7 of 7 | Walks to that door, goes through and asks for the same goal again |

When somebody speaks to her on the way, she does not go on by herself. After such a talk she did something else in 5 of 9 cases.

`VIBQA_ONWARD=0` turns it off.

Also, each of these was several decisions before:

- `fast_travel` is one action in every part of the game. Only a preparing goal had that. In a story part the same request
  opened the map and stopped there.
- `wait_hour` at a shut shop's door at night waits until it opens.
- `sell` includes the gear from the tutorial. It was left out because each piece has a script, which only notes in the
  tutorial's own quest that it was picked up.
- A row in a menu that moved before the click is looked up again.

## Seen in live games (build 359, 2026-12-24)

| Session | What happened |
|---|---|
| `onward_try_002` | From Leyawiin's streets to the smith on an upper floor of the guild hall: 6 steps in a row without a question. She had a full set of steel by decision 18 |
| `amulet_try_001` | From the sewer exit she opened and closed the map five times, and the session ended as stalled |
| `shara_after_006` | From the garden of Weynon Priory to Cloud Ruler Temple with Martin and Jauffre: one request, 7 steps |
| `life_01_010` | From a room in the Mages Guild in Chorrol to a mage inside the one in Cheydinhal: one request, 9 steps |
| `amulet_try_002` | The same save with the fast travel fix: at Weynon Priory with decision 5, and talking to Jauffre with decision 15. She had headed for "Jauffre's Chest" first, which is fixed too |

## Replayed over the recorded games (`nat_01*`, `shara_kv_*`)

| Step it would have taken | She did the same | She did something else |
|---|---|---|
| Through the door | 686 | 16 |
| Acknowledge a notice | 62 | 0 |

Three of the 16 were rests for magicka before a dangerous door. That is why low magicka is now left to her. Seven of the others
are from `shara_kv_rt2` and `shara_kv_tr3`, where she was going in circles.
