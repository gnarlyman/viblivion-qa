# AI-554: Old sessions could not be found on the page

**AI Play / WebUI** · fixed, checked in the browser

The user: "Why can't I see lab backpedal?" The page lists the 24 newest finished sessions of about 3,000. The back-pedal runs are older: 26 lab runs from the
evening of 18 December (`lab-backpedal-…`, `lab3-backpedal-…`) and nine fights from 20 December.

"Finished" now has a search box. It looks through the names and the labels of all sessions. The labels matter: the folders of the 26 lab runs are only dates.
A rare word counts for more than a common one, and a hyphen is the same as a space, so "lab-backpedal" finds all 35. Sessions that are still running stay in the
part above.

The clean-up has deleted the pictures of the 18 December runs. Their turns are still there, and an opened session now says "No pictures kept".
Before, the page asked for the missing pictures and got errors.

Tests: `tests/test_ai_web.py`.
