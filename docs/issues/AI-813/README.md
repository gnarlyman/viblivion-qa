**Class:** AI play / harness issue. Not a game issue.

## What happened

Veyra (`batch1_neutral_041`, build 393) had Porphyric Hemophilia and went to Chorrol's Chapel of Stendarr for the cure. The plan's step was `travel Altar of the Nine`, with the reason "Activate the main altar to cure Porphyric Hemophilia before sleeping."

| Turn | |
| --- | --- |
| 375 | Arrived. The Altar of the Nine (`00010491`) is under the crosshair, 143 units away, no crime mark. |
| 376 | Next step of the plan: the Fighters Guild, "Once cured, seek a safe bed". The altar was not used. |
| 383 | Arrived at a guild bed, still ill. She did not sleep. |
| 384-390 | Left Chorrol to gather plants, still ill. |

Three midnights with this disease and then a sleep make her a vampire.

## Cause

On arrival, `onward._examine` uses a thing that "does something when it is used". It asks `quest_uses.reacts(session, base)`, and that table (`quest_uses._load`) is read from **one master file**. Knights of the Nine gives Chorrol's altar a base of its own, so it is not in the table:

| Altar | Base | On arrival |
| --- | --- | --- |
| Skingrad `00027DBE` (`batch1_neutral_037` t454) | `00064DAD` (master) | used: "examining Altar of the Nine" |
| Leyawiin `00030FA2` (`batch1_knight_039` t9) | `00064DAD` (master) | used: "examining Altar of the Nine" |
| Chorrol `00010491` (`batch1_neutral_041` t375) | `01000E6A` (Knights.esp) | **left** |

The same swap once hid this altar's name (AI-338). That was fixed for names only.

The plan then counts the step as done, because `travel` ended with "arrived". The planner's next plan (turn 376) even began with "Activate the targeted Altar of the Nine immediately", but its steps started at the bed.

## Reach

Any thing whose base a plugin replaces. In the `batch1_*` careers, 12 arrivals at an Altar of the Nine were found and 11 were followed by using it. Most of those were chosen by the decision model, which was not asked here because the next step of the plan went first.

## Possible fix (not tried)

When the base comes from a plugin, look up the master file's base of the placed reference, as `World.placed_name` does for the name (AI-338). Or read the plugins into the table too.

## Evidence

`E:\ViblivionQA\ai_sessions\batch1_neutral_041`: `events.jsonl` turns 371-390, `situation\plans.jsonl` turns 371 and 376, `turns.jsonl` turn 375 (`nearby` lists `0x00010491` with base `0x01000E6A`).

Related: AI-338, AI-793, AI-743.
