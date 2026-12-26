# AI-555: A session from last week was shown as playing

**AI Play / WebUI** · fixed, checked in the browser

`20261218_224844_677d` (label `lab-backpedal-1797659324`) was listed as playing on 25 December. AI Sessions opened straight on it and showed a black picture, and
it took one of the 12 game slots. Its process was long gone, and Windows had given the same process number to a system service.
The start time of such a service cannot be read, and "unknown" counted as "the same process".

A process whose start time cannot be read now counts as the owner only while the session has written something within the last hour.

Tests: `tests/test_play_journal.py`.
