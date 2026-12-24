# AI-447: A talk that had begun ended the asking

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`onward_try_037`, decisions 364 to 367. She spoke to Captain Burd while he was still walking. Nothing had happened when the key was
released, so she sent `ask`. In that moment he turned round and the talk opened. `ask` went on aiming at him under the open list of topics,
twenty looks long, and came back with "You did not get to them". She asked the rest by hand.

## Cause

`ask` walks up to a person and speaks to them. Any end of the walk but "arrived" was taken as not getting there, also when the walk ended
because a box or a talk had come up. In the recordings of the three careers 11 of 398 asks ended like that: eight with the person
she was walking up to, one with a menu that was gone again, two with a quest's notice.

## Fix

- A talk with this person that opens on the way is the talk. `ask` hears the greeting and goes on with the topics.
- A quest's notice is closed, and she walks on.
- When someone else speaks first, `ask` says who, and leaves the answer to her.

The twenty looks are the fault of AI-446: a box that comes up now ends the aiming.

`talk.ask`. Tests: `tests/test_play_talk.py`.
