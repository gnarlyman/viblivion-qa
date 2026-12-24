# AI-380: a decision at every door

**Status: BUILT**, on branch `qa/ai-play-career`. Checked on recordings.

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

`VIBQA_ONWARD=0` turns it off.

## Replayed over the recorded games (`nat_01*`, `shara_kv_*`)

| Step it would have taken | She did the same | She did something else |
|---|---|---|
| Through the door | 686 | 16 |
| Acknowledge a notice | 62 | 0 |

Three of the 16 were rests for magicka before a dangerous door. That is why low magicka is now left to her. Seven of the others
are from `shara_kv_rt2` and `shara_kv_tr3`, where she was going in circles.
