# AI-363 · Can the player reach a Caitiff before it summons?

**No recorded encounter beat the first summon.** Across c58–c79, 44 distinct hostile mage Caitiffs appeared in 16 sessions. None lost HP or came within 180 units before the first summon appeared. Only one came within 400. The observations cover the existing policy. They cannot tell us how an untested rush would perform.

## The time available

| Milestone | Encounters | Median seconds since first alert | Median player-to-caster distance |
|---|---:|---:|---:|
| First observed hostile | 44 | 0 | 889 |
| Cast with a magicka drop | 43 | 1.47 | 937 |
| First summon appeared | 44 | 2.02 | — |

The first summons were 43 Scamps and one Clannfear. The Clannfear in c64 appeared beside a casting Caitiff with no recorded magicka drop. That encounter contributes to the appearance count only. The 43 Scamp releases occurred 1.28–1.83 seconds after the alert. The median closest distance before appearance was 792 units. Removing c72, which later timed out, leaves 0 of 43 encounters reaching 180 or damaging the caster.

The closest approach was c78 `20BD`. At sequence 7928 the player was 725 units away, with no line of sight. At 7933 the caster saw the player at 551. The [cast at 7945](c78_t7889.png) took magicka from 180 to 121.2 at 337 units. The player came within 280 at 7950, then [Scamp 20CB appeared at 7953](c78_t7897.png). This case includes nine chase decisions before hiding and dodging. Even here the player was outside melee range when the spell went off.

## Which travel stops came from EARLY_SUMMONER?

A travel or go-to result named the caster in `hostile_near` before the first summon in **25/44** encounters. Only **seven** of these stops depended on `VIBQA_DUEL_EARLY_SUMMONER`. It lets the player break off travel when an isolated caster alerts out of sight and a route back is available. The next action is a separate decision.

Ten first alerts were out of sight, less than 150 units above or below the player and over 700 but at most 1,500 units away. Replaying the group's frozen `engagement.first_contact` on those observations with the flag on and off changed seven results from no contact to the recorded caster. No ordinary contact was present at those seven steps. The other three lacked a clear entry (c62 `2091`), a usable path (c78 `209B`) or a continuous walked trail to the entry (c78 `20BD`).

All seven changed stops occurred in the Blood Feast after entry via `00085FA4`. Every duel decision between the stop and first summon was `kite`. All seven casters eventually died. The table gives elapsed seconds from first alert. First damage means the first observed caster HP decrease greater than 0.5, regardless of source.

| Session | Caster | Alert seq | Stop turn | Summon seq | Summon (s) | Within 180 (s) | First damage (s) |
|---|---|---:|---:|---:|---:|---:|---:|
| c58 | 2094 | 7266 | 7363 | 7278 | 2.20 | 10.4 | 29.1 |
| c60 | 2092 | 8378 | 8487 | 8390 | 2.20 | 11.5 | 44.2 |
| c69 | 2097 | 8213 | 8325 | 8224 | 2.02 | 10.9 | 12.9 |
| c70 | 2091 | 8103 | 8206 | 8114 | 2.02 | 12.4 | 48.2 |
| c71 | 2093 | 6732 | 6828 | 6743 | 2.02 | 44.0 | 44.5 |
| c73 | 2091 | 7706 | 7819 | 7717 | 2.02 | 25.8 | 29.7 |
| c77 | 208C | 8455 | 8575 | 8466 | 2.02 | 25.9 | 29.1 |

Sequence and turn are separate counters. The stop turn records the model result after the last physical step. The toggle comparison tests the immediate interrupt only. The seven kills cannot establish whether the flag improved survival.

## Reproduction and attribution limits

Run the [first-summon audit](scripts/first_summon.py) from the QA checkout for the encounter counts, timing, distances and logged stops.

```powershell
.\.venv\Scripts\python.exe docs\issues\AI-363\scripts\first_summon.py E:\ViblivionQA\ai_sessions
```

The script reads physical `after` observations in `turns.jsonl` and counts each hostile `00092D9A` reference once per session. Time uses world frames at 60 Hz. It matches a newly observed live summon to a unique hostile mage Caitiff within 400 units. The log has no ownership field. For all 43 first Scamps, the matched caster also showed a cast action and lost more than 30 MP within the preceding 60 frames. The first sample after this loss estimates release. World state between samples is unknown.

The seven flag comparisons additionally used the local `consistent_16` through `consistent_22` snapshots, recorded trail, attacker ledger and ESM pathgrid. To check the result, replay through the alert sequence, then call the frozen `first_contact` with the same previous observation while changing only the flag. The script above reports the ten candidates and recorded stops independently of that replay.

For the separate [repeat-summon analysis](scripts/scamp_recast.py), the original rule gives 31 of 57 gaps under 15 seconds, median 2.3 seconds. Requiring the same caster to show a cast and lose over 30 MP in the 60 frames before **both** appearances supports 28 of those 31, median 2.28 seconds. Tightening this to 45 frames supports 26, median 2.24 seconds. These gaps run from last live sighting to first sighting of the next Scamp. A single caster can contribute more than one gap.

**Decision.** Keep the early stop as an opportunity to pull. The logs give no example of a melee interrupt before a first summon and no basis for enabling a rush. See [Part R](README.md) for the separate tests of waiting and crossing doors.
