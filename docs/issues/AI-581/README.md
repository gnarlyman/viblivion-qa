# AI-581: She stood and listened to small talk for a minute

**AI Play** · fixed in code and tests, checked on recorded waits · seen in `rt_shara_11`

She waits while somebody speaks, so that a quest's scene is not missed. Two mages chatting in the hall held her as well.
The game's own data says which lines are small talk (greetings, goodbyes, idle chatter, "non-quest dialogue"). She no longer waits for those, nor for coughs and lines of one or two words.
On the recorded waits 16 of 40 looks are left, and the eviction scene in Cheydinhal is among them.

Tests: `tests/test_play_smalltalk.py`.
