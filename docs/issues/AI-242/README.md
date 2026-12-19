# AI-242 · Retain evidence of activator attempts across a plan revision

_Formerly H-437._

**Harness / QA Runner, build 135.** `L5_terra_135` activated the [Unusual Painting](painting.png) at decisions 85, 94, 108 and 121. `L5_terra_136` from the earlier ladder checkpoint repeated the [same inspection](../AI-241/painting.png). Changing the proposed method to searching for physical clues offered little help without a record of past attempts.

During a named investigation, remember delivered Activate inputs for activators that remain under the crosshair in the same live cell. Require the same reference in the observation and both picks, validated player, cell and target, adjacent sequences and a delivered key down. Keep at most eight objects and show the three most recent. Keep the evidence through a plan revision with the same priority. Suppress it on a pending or changed journal and clear it when switching priorities. These counts establish attempts. An object may have changed without a journal update.

The regression in `tests/test_play_agenda.py` failed without the record and now excludes wrong picks, undelivered input, harness actions, menus and a changed entry. On `L5_terra_137` decision 0 from `135_t00812` the driver received four inputs for `000348E0`. No puzzle solution or quest-specific identifier is part of the mechanism.
