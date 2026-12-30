**Harness issue (AI play).** `batch1_neutral_143` and `_144`, 2026-12-30, quest The Lady of Paranoia (SE05), stage 55 to 65.

## What happens
Veyra has to overhear Ma'zaddha and Nelrene unseen. The journal says "I was discovered ... I will have to try again another night", several nights in a row. The planner writes steps like "listen. Overhear the conversation from concealment", but `listen` just stands there, upright. No step of a plan can crouch. In between Veyra walks up to Ma'zaddha and talks to them at the meeting place.

## What the game wants (Oblivion.esm)
- `SE05MazaddhaWaitforConversation`: from 0:00 for 4 hours at (42590, 13630, 1440) in Crucible. `SE05NelreneWaitforMazaddha`: from 23:00 for 5 hours beside it.
- `SEMazaddhaSCRIPT`: the talk starts while the player is within 1,000 units and both stand at their places. A detection level of 3 (seen) spoils it.

## Plan
`listen` gets an optional `"unseen": true`: crouch, stay down while listening, say who sees the player if hiding fails, stand up at the end. The planner is told what it is for. The quest guide names the hours.

## Fixed in #250
`listen {"unseen": true}`. Lab `lab953_d` from a save of Veyra: both came at 02:15, the talk was heard, the journal moved on. Incidents 75, 79, 81.
