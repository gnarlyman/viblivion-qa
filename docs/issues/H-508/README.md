# H-508 · Second crash dumps under a numbered name were left behind

**Harness / QA Runner & Scripts** · fixed in `src/vibqa/crash_dumps.py` and `src/vibqa/play/session.py`

## What happens

When the game faults during exit teardown (G-154), WER writes `Oblivion64.exe.<pid>.dmp`. The
CRT keeps destroying static objects, the game faults again, and WER writes a second dump
`Oblivion64.exe(1).<pid>.dmp` 1-7 s later (same PID, thread and fault address).

AI play moved only the first dump into `<session>\crash\`. The second one stayed in
`E:\ViblivionQA\dumps`. On 2026-12-20, 15 of the 46 dumps there were such second copies.
None was the only dump of a crash. The dump triage (2026-12-20) checked each one against the
session folders.

The harness also matched only the plain name. A crash that left only a numbered dump would
have been recorded with no dump.

## Fix

- `crash_dump_path` returns an existing `<exe>(N).<pid>.dmp` when the plain name is absent.
- `find_crash_dump` resolves the name again while it waits for WER to create the file.
- `DumpWatch` (H-80 timeout hold) switches to the numbered file when it appears.
- AI play moves the numbered second dumps into `<session>\crash\` along with the first.
- Tests: `tests/test_crash_dumps.py` and `tests/test_play_crash_dump.py`.

## Related: dumps that really were lost (2026-12-14 to 2026-12-19)

- **DumpCount was 10 until 2026-12-18**, so WER deleted the oldest dumps. That cost 62 DB runs
  and 7 AI sessions their dumps. Each one still has an Application Event 1000 record with the
  faulting offset. It is now 100.
- **An exe named `Oblivion.exe`** (build 288: V#12193, 12270, 12274) doesn't match the
  `LocalDumps\Oblivion64.exe` key. Its dumps go to `%LOCALAPPDATA%\CrashDumps`, which keeps 10.
- **A burst of crashes** (V#12778, five games within about 4 s while WER wrote four 1.1 GB dumps)
  left no WER report at all.
