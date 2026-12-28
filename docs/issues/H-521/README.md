**Class:** Harness / QA Issue (flaky test). **Priority:** low.

`tests/test_live_video.py::test_a_new_resolution_starts_a_new_file_and_both_are_reported` failed once on 2026-12-27 while the whole suite ran in twelve parallel groups beside three running games:

```
tests\test_live_video.py:493: AssertionError
assert ['error', 'saved'] == ['saved', 'saved']
```

The first of the two recordings ended as `error`. Alone the file passed 4 of 4 times (29 tests each). The change under test (AI-836) does not touch video. The cause of the `error` was not looked into; a timeout under load is only a guess.
