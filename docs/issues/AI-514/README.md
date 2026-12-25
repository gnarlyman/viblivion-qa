# AI-514: three visits to Earana's locked room

**AI Play / People** · fixed in `src/vibqa/play/onward.py`

## What happened

`shara_after_068` wanted to talk to Earana, who sleeps in a locked room of The Grey Mare. She asked for her at seven in the
evening, waited an hour, waited until nine in the morning, tried again and gave up. A day later she did the same.

When a *walk* ends at a locked door, `their_day` says when that person gets up ([AI-379](../AI-379/README.md)). When `ask` ends
there, it did not.

## Fix

`ask` gives the same answer.

Test: `tests/test_play_onward.py`.
