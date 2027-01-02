# Lab starts push a career's own entry out of the history cache: its next start re-reads everything

**AI play issue.** File: `src/vibqa/play/checkpoints.py` (`@agy-lead`'s lease, and one of `_CHECKED_BY`). Found by `@claude-lead`.

## Seen
`vanilla_new_knight_066` (Mograsha) was started at 00:20:52 MST on 2027-01-02 and had no game step by 00:26:50. `py-spy` showed
`clean_progress -> _checkpoint_turns` reading old chapters all that time. The game stood still meanwhile.
None of the files that make the cache void had changed since the evening before.

## Cause
- `clean_progress` writes one entry for every save of each session it reads: about 83 for one of today's sessions.
- `_trim` keeps the 256 newest by the time they were WRITTEN. `_recall` does not mark an entry as used.
- Files in `_cache/clean_progress/vanilla_new_knight`: 83 written at 00:04 (`lab_clo1`), 83 at 00:14 (`lab_clo2`), 88 at 00:17-00:18 (another start from her nodes).
  That is 254. The entry her career needed was from the evening before and fell out.

So about three starts from one career's running session are enough, whoever makes them.

## Proposed fix
In `_recall`, after a successful read: `os.utime(path)`. What every start uses then stays, and only what nobody reads falls out.
`REMEMBERED` (256) was chosen when "a session leaves about 40"; twice as many are left now, so 512 (an entry is 0.1 to 0.5 MB).
The file is in `_CHECKED_BY`: to be changed together with something else there, with `tools/carry_history_cache.py` right before the merge.

## Until then
Labs put back what their start pushed out (`@claude-lead`'s lab script does so from now on).
