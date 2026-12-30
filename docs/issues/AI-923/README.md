# A search with more than one hit counted as a failed step, and the trip was dropped

**Class:** Harness / AI Play. Owner: `rt_play/pilot.py::_judge` (is this step of the plan done, failed or still open).

**Seen:** `batch1_neutral_125`, build 406, 2026-12-29, on the Pilgrimage.
- t99 "travel Wayshrine of Zenithar" found two places (one try), t100 she picked one and flew, t102 a bear stopped her. The next plan ("only what comes after them") kept only unfinished steps without a try, so it went on to Stendarr without the prayer to Zenithar.
- t87 to t94: two trips to Stendarr's wayshrine were stopped by enemies. The search after the second fight was "the second failure", and the step was given up.

11 of 176 failed steps in the last 60 career sessions ended this way ("searched"); some of these found nothing at all, which is a real failure.

**Fix:** once she is on her way, the search before the trip no longer counts as a try. Two searches with no step taken still fail the step.
