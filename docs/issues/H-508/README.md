# H-508 · Crash dumps under a numbered name were never linked

**Harness / QA Runner & Scripts** · fixed in `src/vibqa/crash_dumps.py`

## What was wrong

WER sometimes names a dump `Oblivion64.exe(1).<pid>.dmp` instead of `Oblivion64.exe.<pid>.dmp`.
`crash_dump_path` only built the plain name, so the runner and AI play (`_keep_crash_dump`) never
found those dumps. The run or session recorded a crash with no dump, while the dump sat in
`E:\ViblivionQA\dumps`.

On 2026-12-20 that folder held 46 dumps; 18 had the `(1)` name (2026-12-18 to 2026-12-19).

## Fix

- `crash_dump_path` returns an existing `<exe>(N).<pid>.dmp` when the plain name is absent.
- `find_crash_dump` resolves the name again while it waits for WER to create the file.
- `DumpWatch` (H-80 timeout hold) switches to the numbered file when it appears.
- Tests: `tests/test_crash_dumps.py`.
