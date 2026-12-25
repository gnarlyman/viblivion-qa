# AI-453: Kvatch is a town and not a shield, and some roads have to be walked

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`onward_try_038`, decisions 130 to 159, the Anvil Recommendation. Arielle had told her to follow the Gold Road toward Kvatch, where an
ambush waits. She asked to travel to "Kvatch", and

- was led to "Kvatch Shield", which hangs in Savlian Matius's tent, then to a road sign, and to the gate only when she chose it herself,
- was taken there on the map, twice, past the ambush. She had written "on foot" into her reason. There was no way to say it in the action.

## Cause

- A town has no entry of its own name among the things that a search finds. All that was left were things with the word in their name, and
  with one door before all of them the first one was taken.
- A far trip looks at the map first, always.

## Fix

- For the name of a town the nearest gate or door to it is meant, unless she is in it already. Road signs are never a goal. On 10,397
  recorded searches this changes only towns: mostly where she had to choose among four doors that lead to the same street.
- `travel` takes `on_foot`: the map stays closed for the whole trip, through all doors. The instructions say when: a quest says to follow a
  road, or somebody waits along it.

Live: `onward_try_039`, decisions 4 to 12. She walked from Kvatch to the Brina Cross Inn and back on foot. "Kvatch" meant its gate, and in
front of it Caminalda attacked her, as the quest wants.

`onward._found`, `onward.asked`, `v3.validate_reply_v3`. Tests: `tests/test_play_onward.py`.
