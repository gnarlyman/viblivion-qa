# AI-198 · Avoid CLI imports during an offline continuation review

_Formerly H-392._

**Harness / QA Runner.** The build 135 session `L5_terra_110` had already loaded the play CLI when the recovery audit began importing a new retry limit from that module. Its game stopped cleanly, the result and 237 decisions were on disk and status was finished. The final work review raised `ImportError` and interrupted CLI reporting.

The CLI and offline audit now use a small shared retry policy. Missing review dependencies produce an unaudited diagnostic with no examples. Both controls failed on the prior code and 78 work history and recovery tests passed after the change.

Re-running only the write-once review against the original closed recording yielded one audited Canvas the Castle interval of 74 decisions. The original failed turn-limit verdict and timeline stand. No new play, reference edit or invented completion.
