# AI-670: Three minutes of waiting after every change in the healing code

**AI Play / Start** · fixed in code and tests · found on 2026-12-26

A session that goes on from a checkpoint first checks the whole history of the character. The result is remembered ([AI-528](../AI-528/README.md)) until one of 16 source files changes. One of them is `care.py`, which is worked on often. The check uses two small functions of it. Each change cost 164 seconds at the next start of every character.

**Fix:** of `care.py` only those functions count. In the other files a change of comments or docstrings no longer counts. A test fails if the check begins to use more of `care.py`.

Tests: `tests/test_play_checkpoint_lineage.py`.
