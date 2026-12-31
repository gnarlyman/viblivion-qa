**Harness / QA Issue.** Not a game bug: build 410 did nothing wrong.

## What happened
2026-12-31 08:26:08 MST: the game of `batch1_knight` (PID 27736, build 410, 9.7 hours old) ended during a door change. Exit code 143, no crash report, no entry in the Windows log, and an orderly `exit:` line in `shim.log`. The career went on by itself at 08:27 from `batch1_knight_194_t08398` (PID 23136, build 410).

## Cause
`claude-lead`'s own command. A measuring script ran under Git Bash's `timeout 200`, begun 08:22:48, and reached its limit at 08:26:08. 143 is 128 + 15, the signal `timeout` sends.

Git Bash ends a command together with its "descendants", and finds those by parent number only. The session that had started the game was long gone, so Windows was free to give its number to a new process. The likely course: a helper of the script had that number, so the game looked like its child. The number itself was not recorded, so this last step is inferred.

## Who is at risk
Every game whose starting session has ended: all five on build 408 (parents 28760, 20476, 18244, 33348, 16144, all gone). Any agent's `timeout`, or a cut-off command in Git Bash, can hit one. `taskkill /T` also goes by parent numbers.

## Done
`claude-lead`'s scripts now use a time limit that ends only its own processes, through a Windows job. Tested: exit codes pass through, a cut-off command takes its own child with it, the games stay.

## Open
- The harness could start games under a parent that lives as long as they do (the career supervisor), so that the number stays taken.
- A game that ends with 143 (or 137) should be reported as "ended by a tool", not as an engine quit.
