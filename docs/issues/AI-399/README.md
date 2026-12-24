# AI-399: Two processes for one character

**Status: FIXED on 2026-12-24 in tests.**

`play stop` ends the session, and the process of the career then writes down the last save. `onward_try` was started again ten
seconds after such a stop. The new process read the state before the old one had written it, and began at the save before.

A career now writes down which process plays it (`playing.json`). A new one waits up to 90 seconds until that process has
ended, and refuses to start if it has not (`career.alone`). A process number that Windows has given to another program does not
count.
